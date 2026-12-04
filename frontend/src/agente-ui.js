import { askAgent } from './services/api.js';

const input = document.getElementById('agent-input');
const sendBtn = document.getElementById('agent-send');
const statusMsg = document.getElementById('agent-status');
const replyBox = document.getElementById('agent-reply');
const traceBox = document.getElementById('agent-trace');
const routeBadge = document.getElementById('agent-route');

if (input && sendBtn) {
  // Botones de ejemplos rápidos para demostrar tus casos en vivo
  document.querySelectorAll('[data-agent-example]').forEach((btn) => {
    btn.addEventListener('click', () => {
      input.value = btn.dataset.agentExample;
      input.focus();
    });
  });

  sendBtn.addEventListener('click', async () => {
    const mensaje = input.value.trim();
    if (!mensaje) {
      statusMsg.textContent = 'Escribe una consulta o pega una reseña antes de enviar.';
      return;
    }

    sendBtn.disabled = true;
    statusMsg.textContent = 'El agente está evaluando la ruta y ejecutando herramientas…';
    routeBadge.textContent = 'Procesando…';

    try {
      const data = await askAgent(mensaje);
      replyBox.textContent = data.respuesta;
      routeBadge.textContent = data.traza?.ruta_seleccionada || 'Completado';
      traceBox.textContent = JSON.stringify(data.traza, null, 2);
      statusMsg.textContent = 'Respuesta generada con trazabilidad completa.';
    } catch (error) {
      replyBox.textContent = error.message;
      routeBadge.textContent = 'Error';
      statusMsg.textContent = 'No se pudo completar la consulta al agente.';
    } finally {
      sendBtn.disabled = false;
    }
  });
}
