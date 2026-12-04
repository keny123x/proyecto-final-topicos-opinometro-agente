import json
import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types
from api.registro import logger

# Busca api/.env explícitamente
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise RuntimeError(f"Falta GEMINI_API_KEY en el archivo {ENV_PATH}")

client = genai.Client(api_key=api_key)

# --- PATRÓN 7: ROUTER Y ESPECIALISTAS ---

def clasificar_intencion_router(mensaje: str) -> str:
    """Clasifica la solicitud del usuario en una ruta especializada."""
    prompt = f"""
    Eres un enrutador de intenciones para una API de análisis de reseñas (hoteles, restaurantes, productos).
    Clasifica el mensaje del usuario en UNA sola categoría exacta:
    - ANALIZAR_RESENA: El usuario incluye el texto de una reseña para analizar su sentimiento o responderle.
    - INFO_MODELO: El usuario pregunta por el rendimiento, precisión, accuracy o métricas del modelo.
    - INCOMPLETA: El usuario quiere analizar una reseña pero NO incluyó el texto de la reseña.
    - FUERA_DE_ALCANCE: Cualquier otro tema ajeno a reseñas o al clasificador (ej. clima, recetas, programación).

    Mensaje: "{mensaje}"
    Responde únicamente con el nombre de la categoría.
    """
    resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    return resp.text.strip().upper()

# --- FLUJO PRINCIPAL CON PATRÓN 1 (TOOL USE) ---

def ejecutar_agente(mensaje_usuario: str, fn_clasificar, fn_metricas) -> dict:
    traza = {
        "entrada": mensaje_usuario,
        "ruta_seleccionada": None,
        "herramientas_ejecutadas": [],
        "resultado_herramienta": None,
        "error": None
    }

    # 1. Validación de entrada
    if not mensaje_usuario or not mensaje_usuario.strip():
        traza["error"] = "Mensaje vacío"
        return {"respuesta": "Por favor, escribe una consulta o pega una reseña.", "traza": traza}

    # 2. Decisión de ruta (Patrón Router)
    try:
        ruta = clasificar_intencion_router(mensaje_usuario)
    except Exception as e:
        traza["error"] = f"Error en el LLM Router: {str(e)}"
        logger.error(f"[AGENTE ERROR] {traza['error']}")
        return {"respuesta": "El servicio de inteligencia artificial no está disponible en este momento.", "traza": traza}

    traza["ruta_seleccionada"] = ruta
    logger.info(f"[AGENTE ROUTER] Ruta: {ruta}")

    if "INCOMPLETA" in ruta:
        return {
            "respuesta": "Con gusto te ayudo. Por favor, escribe o pega el texto de la reseña que deseas analizar.",
            "traza": traza
        }

    if "FUERA_DE_ALCANCE" in ruta:
        return {
            "respuesta": "Soy el asistente del Clasificador de Reseñas. Solo puedo analizar opiniones de clientes o informarte sobre las métricas del modelo.",
            "traza": traza
        }

    # 3. Definición de herramientas reales (Patrón Tool Use)
    def herramienta_predecir_sentimiento(texto_resena: str) -> dict:
        """Ejecuta el modelo real del primer parcial sobre una reseña."""
        try:
            res = fn_clasificar(texto_resena)
            return {
                "sentimiento": res["sentimiento"],
                "confianza": res["porcentaje"],
                "modo": res["modo"]
            }
        except Exception as e:
            return {"error": f"Fallo en el servicio de predicción: {str(e)}"}

    def herramienta_obtener_metricas() -> dict:
        """Consulta las métricas reales del modelo desde la API."""
        try:
            return fn_metricas()
        except Exception as e:
            return {"error": f"No se pudieron obtener las métricas: {str(e)}"}

    herramientas = [herramienta_predecir_sentimiento] if "ANALIZAR_RESENA" in ruta else [herramienta_obtener_metricas]

    instruccion = (
        "Eres el asistente inteligente de la API de Sentimiento de Reseñas. "
        "Usa obligatoriamente la herramienta disponible para obtener datos reales. "
        "Si la herramienta devuelve un campo 'error', comunícalo claramente al usuario sin inventar resultados. "
        "Si la reseña resulta Negativa, redacta también una breve sugerencia de respuesta empática para el cliente."
    )

    # 4. Ejecución acotada (máximo 1 ronda de herramienta)
    try:
        chat = client.chats.create(
            model="gemini-2.5-flash",
            config=types.GenerateContentConfig(
                system_instruction=instruccion,
                tools=herramientas,
                temperature=0.2
            )
        )
        respuesta_llm = chat.send_message(mensaje_usuario)

        for msg in chat.get_history():
            for part in msg.parts:
                if part.function_call:
                    traza["herramientas_ejecutadas"].append(part.function_call.name)
                if part.function_response:
                    traza["resultado_herramienta"] = part.function_response.response
                    if "error" in str(part.function_response.response):
                        traza["error"] = part.function_response.response

        logger.info(f"[AGENTE TRAZA] {json.dumps(traza, ensure_ascii=False)}")
        return {"respuesta": respuesta_llm.text, "traza": traza}

    except Exception as e:
        traza["error"] = str(e)
        logger.error(f"[AGENTE ERROR] {traza['error']}")
        return {"respuesta": "Ocurrió un error al procesar tu solicitud con el agente.", "traza": traza}
