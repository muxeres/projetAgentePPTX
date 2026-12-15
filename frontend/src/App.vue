<script setup>
import { computed, onMounted, ref } from 'vue'

const plantilla = ref(null)
const fuentes = ref([])
const ideaCentral = ref('')
const idTrabajo = ref('')
const resultado = ref(null)

const apiLista = ref(false)
const ocupado = ref(false)
const descargado = ref(false)
const estado = ref('SIN_CARGAR')
const mensaje = ref('')
const error = ref('')

const inputPlantilla = ref(null)
const inputFuentes = ref(null)

const pendiente = computed(
  () => estado.value === 'PENDIENTE_SUPERVISION'
)

const puedeDescargar = computed(() =>
  ['COMPLETADO', 'BORRADOR'].includes(estado.value)
)

const puedeEnsamblar = computed(() =>
  apiLista.value &&
  !ocupado.value &&
  !idTrabajo.value &&
  plantilla.value !== null &&
  fuentes.value.length > 0 &&
  ideaCentral.value.trim().length >= 3 &&
  ideaCentral.value.trim().length <= 1500
)

const bloquearEdicion = computed(
  () => ocupado.value || Boolean(idTrabajo.value)
)

const instruccionesListas = computed(() => {
  const longitud = ideaCentral.value.trim().length
  return longitud >= 3 && longitud <= 1500
})

const auditoriaDisponible = computed(
  () => Boolean(resultado.value?.reporte_auditoria)
)

const etapas = computed(() => [
  { nombre: 'Plantilla base', icono: 'layers', listo: !!plantilla.value },
  { nombre: 'Fuentes documentales', icono: 'files', listo: fuentes.value.length > 0 },
  { nombre: 'Instrucciones del usuario', icono: 'edit', listo: instruccionesListas.value },
  { nombre: 'Contexto RAG', icono: 'database', listo: Boolean(resultado.value) },
  { nombre: 'Ensamblado PPTX', icono: 'slide', listo: puedeDescargar.value },
  { nombre: 'Auditoría y descarga', icono: 'download', listo: descargado.value }
])

const capacidades = computed(() => [
  { nombre: 'Plantillas', icono: 'layers', listo: !!plantilla.value },
  { nombre: 'Instrucciones', icono: 'edit', listo: instruccionesListas.value },
  { nombre: 'IA asistida', icono: 'spark', listo: Boolean(resultado.value) },
  { nombre: 'Auditoría', icono: 'search', listo: auditoriaDisponible.value },
  { nombre: 'Exportación', icono: 'download', listo: descargado.value },
  { nombre: 'Trazabilidad', icono: 'trace', listo: Boolean(resultado.value?.trace_id) }
])

const diagnostico = computed(() => [
  { nombre: 'Conexión API', listo: apiLista.value },
  { nombre: 'Plantilla seleccionada', listo: !!plantilla.value },
  { nombre: 'Fuentes cargadas', listo: Boolean(idTrabajo.value) },
  { nombre: 'Auditoría', listo: auditoriaDisponible.value }
])

const estados = {
  SIN_CARGAR: 'Preparando proyecto',
  CARGANDO: 'Cargando documentos',
  CARGADO: 'Documentos disponibles',
  PROCESANDO: 'Procesando presentación',
  PENDIENTE_SUPERVISION: 'Requiere revisión humana',
  COMPLETADO: 'Presentación disponible',
  BORRADOR: 'Borrador disponible',
  BLOQUEADO: 'Ensamblaje bloqueado',
  ERROR: 'Error de procesamiento'
}

async function consultar(ruta, opciones = {}) {
  const respuesta = await fetch(`/api${ruta}`, opciones)

  if (!respuesta.ok) {
    let detalle = `Error HTTP ${respuesta.status}`

    if (respuesta.headers.get('content-type')?.includes('application/json')) {
      const datos = await respuesta.json()

      detalle = datos.mensaje ||
        (typeof datos.detail === 'string' ? datos.detail : detalle)
    }

    throw new Error(detalle)
  }

  return respuesta
}

async function consultarJSON(ruta, opciones = {}) {
  const respuesta = await consultar(ruta, opciones)

  if (!respuesta.headers.get('content-type')?.includes('application/json')) {
    throw new Error('La respuesta recibida no corresponde a FastAPI.')
  }

  return respuesta.json()
}

async function verificarAPI() {
  try {
    const datos = await consultarJSON('/salud')

    apiLista.value = datos.estado === 'ok' && datos.grafo_listo === true
  } catch {
    apiLista.value = false
  }
}

function seleccionarPlantilla(evento) {
  plantilla.value = evento.target.files[0] ?? null
}

function seleccionarFuentes(evento) {
  fuentes.value = Array.from(evento.target.files)
}

function aplicarResultado(datos) {
  resultado.value = datos
  estado.value = datos.estado
  mensaje.value = estados[datos.estado] ?? datos.estado
}

async function ensamblar() {
  if (!puedeEnsamblar.value) return

  ocupado.value = true
  error.value = ''

  try {
    estado.value = 'CARGANDO'
    mensaje.value = 'Enviando plantilla y fuentes documentales.'

    const formulario = new FormData()

    formulario.append('plantilla', plantilla.value)

    fuentes.value.forEach(archivo => {
      formulario.append('fuentes', archivo)
    })

    const carga = await consultarJSON('/archivos', {
      method: 'POST',
      body: formulario
    })

    idTrabajo.value = carga.id_trabajo

    estado.value = 'PROCESANDO'
    mensaje.value = 'El agente está procesando los documentos.'

    const datos = await consultarJSON('/ensamblar-trabajo', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        id_trabajo: idTrabajo.value,
        idea_central: ideaCentral.value.trim()
      })
    })

    aplicarResultado(datos)
  } catch (excepcion) {
    estado.value = 'ERROR'
    mensaje.value = ''
    error.value = excepcion.message
  } finally {
    ocupado.value = false
  }
}

async function supervisar(aprobar) {
  if (!pendiente.value || ocupado.value) return

  ocupado.value = true
  error.value = ''
  estado.value = 'PROCESANDO'

  try {
    const datos = await consultarJSON(
      `/supervision/${idTrabajo.value}`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ aprobar })
      }
    )

    aplicarResultado(datos)
  } catch (excepcion) {
    estado.value = 'ERROR'
    error.value = excepcion.message
  } finally {
    ocupado.value = false
  }
}

async function descargar() {
  if (!puedeDescargar.value || ocupado.value) return

  ocupado.value = true
  error.value = ''

  try {
    const respuesta = await consultar(
      `/descargar/${idTrabajo.value}`
    )

    if (!respuesta.headers.get('content-type')
      ?.includes('presentationml.presentation')) {
      throw new Error('El archivo recibido no corresponde a un PPTX.')
    }

    const archivo = await respuesta.blob()
    const url = URL.createObjectURL(archivo)
    const enlace = document.createElement('a')

    enlace.href = url
    enlace.download = estado.value === 'BORRADOR'
      ? 'presentacion_borrador.pptx'
      : 'presentacion.pptx'

    document.body.appendChild(enlace)
    enlace.click()
    enlace.remove()

    setTimeout(() => URL.revokeObjectURL(url), 1000)

    descargado.value = true
  } catch (excepcion) {
    error.value = excepcion.message
  } finally {
    ocupado.value = false
  }
}

function nuevoProyecto() {
  plantilla.value = null
  fuentes.value = []
  ideaCentral.value = ''
  idTrabajo.value = ''
  resultado.value = null
  estado.value = 'SIN_CARGAR'
  mensaje.value = ''
  error.value = ''
  descargado.value = false

  if (inputPlantilla.value) inputPlantilla.value.value = ''
  if (inputFuentes.value) inputFuentes.value.value = ''
}

onMounted(verificarAPI)
</script>

<template>
  <main class="workspace">
    <h1 class="sr-only">Store Template Pilot</h1>
    <svg class="icon-library" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <symbol id="tp-layers" viewBox="0 0 24 24">
          <path d="m12 2 10 5-10 5L2 7l10-5Zm-10 10 10 5 10-5M2 17l10 5 10-5" />
        </symbol>
        <symbol id="tp-files" viewBox="0 0 24 24">
          <rect x="3" y="6" width="14" height="16" rx="2" />
          <path d="M7 6V2h9l5 5v12h-4M16 2v5h5M6 11h8M6 15h8M6 19h5" />
        </symbol>
        <symbol id="tp-edit" viewBox="0 0 24 24">
          <path d="m3 17 13-13a2.1 2.1 0 0 1 3 0l1 1a2.1 2.1 0 0 1 0 3L7 21l-5 1 1-5Zm11-11 4 4M3 17l4 4" />
        </symbol>
        <symbol id="tp-database" viewBox="0 0 24 24">
          <ellipse cx="12" cy="5" rx="9" ry="3" />
          <path d="M3 5v14c0 4 18 4 18 0V5M3 12c0 4 18 4 18 0" />
        </symbol>
        <symbol id="tp-slide" viewBox="0 0 24 24">
          <rect x="2" y="3" width="20" height="14" rx="1" />
          <path d="M12 17v5m-5 0h10M10 7l5 3-5 3V7Z" />
        </symbol>
        <symbol id="tp-download" viewBox="0 0 24 24">
          <path d="M12 2v14m-5-5 5 5 5-5M3 17v5h18v-5" />
        </symbol>
        <symbol id="tp-upload" viewBox="0 0 24 24">
          <path d="M12 17V3m-5 5 5-5 5 5M3 17v5h18v-5" />
        </symbol>
        <symbol id="tp-folder" viewBox="0 0 24 24">
          <path d="M2 6a2 2 0 0 1 2-2h6l2 3h8a2 2 0 0 1 2 2v11H2V6Z" />
        </symbol>
        <symbol id="tp-spark" viewBox="0 0 24 24">
          <path d="M12 2l2.8 7.2L22 12l-7.2 2.8L12 22l-2.8-7.2L2 12l7.2-2.8L12 2Z" />
        </symbol>
        <symbol id="tp-search" viewBox="0 0 24 24">
          <circle cx="10" cy="10" r="7" /><path d="m15 15 7 7" />
        </symbol>
        <symbol id="tp-trace" viewBox="0 0 24 24">
          <circle cx="12" cy="4" r="3" />
          <circle cx="5" cy="20" r="3" />
          <circle cx="19" cy="20" r="3" />
          <path d="M12 7v5m0 0-7 5m7-5 7 5" />
        </symbol>
        <symbol id="tp-robot" viewBox="0 0 24 24">
          <rect x="4" y="7" width="16" height="14" rx="5" />
          <circle cx="12" cy="2.5" r="1.5" />
          <path d="M12 4v3M1 11v6m22-6v6m-15-1h8" />
          <circle cx="8" cy="12" r="1" /><circle cx="16" cy="12" r="1" />
        </symbol>
        <symbol id="tp-pptx" viewBox="0 0 24 24">
          <path d="M5 2h9l5 5v15H5V2Zm9 0v5h5" />
          <rect x="2" y="10" width="20" height="8" rx="1" fill="#052820" />
          <text x="12" y="15.7" text-anchor="middle" font-size="5.5" font-family="system-ui, sans-serif" fill="currentColor" stroke="none">PPTX</text>
        </symbol>
      </defs>
    </svg>
    <div class="canvas-scroll">
      <section class="canvas" aria-label="Panel interactivo Store Template Pilot">
        <img class="artwork" src="/assets/template-pilot-base.webp" width="1447" height="1087" alt="Entorno tecnológico de Store Template Pilot con la agente, marcos luminosos y conexiones" />

        <ol class="workflow" aria-label="Etapas del ensamblaje">
          <li v-for="(paso, indice) in etapas" :key="paso.nombre" class="slot workflow-step" :class="['workflow-' + (indice + 1), { complete: paso.listo }]">
            <svg class="icon" aria-hidden="true"><use :href="`#tp-${paso.icono}`" /></svg>
            <span>{{ paso.nombre }}</span>
            <span class="sr-only">{{ paso.listo ? 'completado' : 'pendiente' }}</span>
          </li>
        </ol>

        <ul class="slot capabilities" aria-label="Indicadores del proyecto">
          <li v-for="item in capacidades" :key="item.nombre" class="check-row" :class="{ complete: item.listo }">
            <svg class="icon" aria-hidden="true"><use :href="`#tp-${item.icono}`" /></svg>
            <span>{{ item.nombre }}</span>
            <span class="check-box" aria-hidden="true">{{ item.listo ? '✓' : '–' }}</span>
            <span class="sr-only">{{ item.listo ? 'completado' : 'pendiente' }}</span>
          </li>
        </ul>

        <label class="slot upload-button template-upload" :class="{ disabled: bloquearEdicion }">
          <svg class="icon" aria-hidden="true"><use href="#tp-folder" /></svg>
          <span>Seleccionar PPTX</span>
          <input ref="inputPlantilla" type="file" accept=".pptx" :disabled="bloquearEdicion" @change="seleccionarPlantilla" />
        </label>
        <div class="slot file-summary template-summary" :class="{ complete: plantilla }" :title="plantilla?.name || ''">
          <span v-if="plantilla" aria-hidden="true">✓</span>
          <span>{{ plantilla?.name || 'Sin plantilla seleccionada' }}</span>
        </div>

        <label class="slot upload-button sources-upload" :class="{ disabled: bloquearEdicion }">
          <svg class="icon" aria-hidden="true"><use href="#tp-upload" /></svg>
          <span>Cargar archivos</span>
          <input ref="inputFuentes" type="file" accept=".txt,.md,.xlsx,.pdf,.csv,.json,.docx,.pptx" multiple :disabled="bloquearEdicion" @change="seleccionarFuentes" />
        </label>
        <div class="slot file-summary sources-summary" :class="{ complete: fuentes.length }">
          <template v-if="fuentes.length">
            <div>{{ fuentes.length }} documento(s) seleccionado(s)</div>
            <div v-for="(archivo, indice) in fuentes" :key="indice" :title="archivo.name">{{ archivo.name }}</div>
          </template>
          <span v-else>PDF · XLSX · CSV · JSON · DOCX · PPTX · TXT · MD</span>
        </div>

        <ul class="slot diagnostics" aria-label="Estado del agente">
          <li v-for="(item, indice) in diagnostico" :key="item.nombre" class="status-row" :class="{ complete: item.listo }">
            <button v-if="indice === 0" type="button" class="connection-button" :disabled="ocupado" @click="verificarAPI" title="Verificar conexión con FastAPI">
              <span class="status-light" aria-hidden="true"></span>
              <span>Conexión API</span>
              <span class="connection-label">{{ item.listo ? 'OK' : 'Verificar' }}</span>
            </button>
            <template v-else>
              <span class="status-light" aria-hidden="true"></span>
              <span>{{ item.nombre }}</span>
              <span class="sr-only">{{ item.listo ? 'completado' : 'pendiente' }}</span>
            </template>
          </li>
        </ul>

        <div class="slot instructions">
          <label class="sr-only" for="idea-central">Instrucciones y solicitudes a la IA</label>
          <textarea id="idea-central" v-model="ideaCentral" maxlength="1500" :disabled="bloquearEdicion" aria-describedby="idea-counter" placeholder="Describe el objetivo de tu presentación, qué información debe incorporar y qué contenido debe conservar..."></textarea>
          <span id="idea-counter" class="counter">{{ ideaCentral.length }} / 1500</span>
        </div>

        <div class="slot actions" aria-label="Acciones del proyecto">
          <button type="button" class="action-button" :disabled="ocupado || pendiente" @click="nuevoProyecto">Nuevo proyecto</button>
          <button type="button" class="action-button primary" :disabled="!puedeEnsamblar" @click="ensamblar">{{ ocupado && estado === 'PROCESANDO' ? 'Procesando...' : 'Ensamblar' }}</button>
          <button type="button" class="action-button" :disabled="!puedeDescargar || ocupado" @click="descargar">Descargar PPTX</button>
        </div>
      </section>
    </div>

    <section class="execution-details" aria-label="Resultados y supervisión">
      <div class="execution-status" role="status" aria-live="polite">
        <span class="status-light" :class="{ online: apiLista, busy: ocupado, failed: estado === 'ERROR' || estado === 'BLOQUEADO' }" aria-hidden="true"></span>
        {{ estados[estado] || estado }}
        <span v-if="mensaje && mensaje !== estados[estado]">· {{ mensaje }}</span>
        <span v-if="idTrabajo" class="trace-id">Trabajo: {{ idTrabajo.slice(0, 12) }}</span>
      </div>
      <p v-if="error" class="error-message" role="alert">{{ error }}</p>
      <section v-if="pendiente" class="supervision">
        <h2>Revisión humana requerida</h2>
        <p>{{ resultado?.interrupcion?.motivo }}</p>
        <div v-for="(campo, indice) in resultado?.interrupcion?.asignaciones_con_bloqueo || []" :key="indice" class="blocked-field">
          <strong>Diapositiva {{ campo.slide_idx + 1 }}</strong>
          <p>{{ campo.texto_propuesto }}</p>
          <small>{{ campo.motivo_bloqueo }}</small>
        </div>
        <div class="review-actions">
          <button type="button" class="action-button primary" :disabled="ocupado" @click="supervisar(true)">Aprobar</button>
          <button type="button" class="action-button" :disabled="ocupado" @click="supervisar(false)">Rechazar</button>
        </div>
      </section>
      <div v-if="resultado" class="metrics" aria-label="Métricas de la ejecución">
        <span v-if="auditoriaDisponible">Cobertura: <strong>{{ resultado.cobertura_pct ?? 0 }} %</strong></span>
        <span>Tokens: <strong>{{ resultado.uso_tokens?.total_tokens ?? '—' }}</strong></span>
        <span>Costo USD: <strong>{{ resultado.costo_usd ?? '—' }}</strong></span>
        <span v-if="resultado.trace_id">Traza: <strong>{{ resultado.trace_id }}</strong></span>
      </div>
    </section>
  </main>
</template>


<style scoped>
:global(html), :global(body) { margin: 0; min-width: 0; min-height: 100%; background: #021714; }
:global(body) { display: block; color: #e7f3ec; font-family: system-ui, sans-serif; }
:global(body #app) { display: block; width: 100%; max-width: none; min-height: 100vh; margin: 0; padding: 0; border: 0; text-align: left; }
.workspace { --neon: #66f5ce; --gold: #e9d6a9; --muted: #9dc5b8; width: 100%; min-height: 100vh; margin: 0; background: #021714; }
.workspace, .workspace * { box-sizing: border-box; }
.canvas-scroll { overflow-x: auto; width: 100%; }
.canvas { position: relative; isolation: isolate; width: 100%; min-width: 900px; max-width: 1700px; aspect-ratio: 1447 / 1087; margin: 0 auto; container-type: inline-size; background: #04251f; }
.artwork { position: absolute; inset: 0; width: 100%; height: 100%; display: block; object-fit: contain; pointer-events: none; }
.slot { position: absolute; z-index: 1; min-width: 0; margin: 0; }
.icon-library, .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.icon { flex: 0 0 auto; width: 1.75cqw; height: 1.75cqw; fill: none; stroke: currentColor; stroke-width: 1.65; stroke-linecap: round; stroke-linejoin: round; }
.workflow { list-style: none; padding: 0; margin: 0; }
.workflow-step { display: flex; align-items: center; gap: .75cqw; padding: .15cqw 1cqw; border: .08cqw solid #62b9a6; border-radius: .65cqw; color: #dcece5; background: linear-gradient(115deg, #104b3e, #04201a 75%); font-size: 1.02cqw; font-weight: 500; line-height: 1.1; white-space: nowrap; }
.workflow-step.complete { border-color: var(--neon); color: #ddfff1; box-shadow: inset 0 0 .8cqw #36e9a83d, 0 0 .65cqw #45f5b64d; }
.capabilities, .diagnostics { display: flex; flex-direction: column; padding: .2cqw .55cqw; list-style: none; border: 1px solid #53ac96; border-radius: .55cqw; background: linear-gradient(100deg, #0a332a, #041f19); }
.capabilities { border: none; border-radius: .25cqw; }
.check-row, .status-row { display: flex; flex: 1; min-height: 0; align-items: center; gap: .65cqw; color: #c6dfd4; border-bottom: 1px solid #467b6a80; font-size: 1.1cqw; line-height: 1; white-space: nowrap; }
.check-row:last-child, .status-row:last-child { border: 0; }
.check-box { display: grid; place-items: center; margin-left: auto; width: 1.65cqw; height: 1.65cqw; flex-shrink: 0; border: 1px solid #7b9e92; border-radius: .25cqw; color: #8aa99c; font-size: 1.25cqw; }
.complete { color: var(--neon); }
.complete .check-box { border-color: var(--neon); color: var(--neon); box-shadow: 0 0 .7cqw #3deca36b; }
.upload-button, .action-button { display: inline-flex; justify-content: center; align-items: center; gap: .75cqw; padding: .3cqw .7cqw; border: .09cqw solid #8ae1c9; border-radius: .65cqw; background: linear-gradient(130deg, #145443, #04251d); color: #e7f3ec; font: inherit; font-size: 1.25cqw; cursor: pointer; box-shadow: inset 0 0 .8cqw #35d5aa33, 0 0 .7cqw #45d9a75c; }
.upload-button input { position: absolute; width: 1px; height: 1px; opacity: 0; }
.upload-button:focus-within, button:focus-visible, textarea:focus-visible { outline: 2px solid var(--gold); outline-offset: 2px; }
.upload-button.disabled, button:disabled { cursor: not-allowed; color: #93aaa1; border-color: #43675c; background: #092b23; box-shadow: none; }
button:not(:disabled):hover, .upload-button:not(.disabled):hover { border-color: var(--neon); background: #18634c; box-shadow: 0 0 .9cqw #51f0b680; }
.file-summary { display: flex; flex-direction: column; justify-content: safe center; align-items: center; gap: .15cqw; padding: .15cqw .4cqw; overflow: auto; background: #04251f; color: #c7ded3; font-size: .97cqw; line-height: 1.25; text-align: center; overflow-wrap: anywhere; }
.file-summary.complete { color: var(--neon); }
.template-summary { flex-direction: row; }
.status-row { font-size: 1.08cqw; padding: 0 .5cqw; }
.status-light { display: inline-block; flex: 0 0 auto; width: .9em; height: .9em; border-radius: 50%; border: 1px solid #9cafa7; background: #5d7770; }
.complete .status-light, .status-light.online { background: var(--neon); border-color: #cbffe8; box-shadow: 0 0 .7em var(--neon); }
.status-light.busy { background: var(--gold); border-color: var(--gold); }
.status-light.failed { background: #f4ab95; border-color: #f4ab95; }
.connection-button { display: flex; align-items: center; gap: .65cqw; width: 100%; min-height: 0; padding: 0; border: 0; border-radius: .2cqw; color: inherit; background: none; font: inherit; cursor: pointer; text-align: left; }
.connection-button .connection-label { margin-left: auto; font-size: .85cqw; color: var(--muted); }
.connection-button:not(:disabled):hover { box-shadow: none; color: var(--neon); }
.connection-button:disabled { background: transparent; }
.instructions { display: flex; flex-direction: column; border: 1px solid #96cbb9; border-radius: .55cqw; background: #042720; overflow: hidden; }
.instructions textarea { display: block; width: 100%; min-height: 0; flex: 1; padding: .65cqw .9cqw .25cqw; resize: none; border: 0; outline: none; background: transparent; color: #e7f3ec; font: inherit; font-size: 1.11cqw; line-height: 1.35; }
.instructions textarea::placeholder { color: #c1d3cc; opacity: 1; }
.instructions:focus-within { outline: 1px solid var(--neon); }
.counter { color: var(--muted); text-align: right; font-size: .75cqw; line-height: 1.2; padding: 0 .7cqw .25cqw; }
.actions { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .35cqw; padding: .25cqw; align-items: stretch; background: #04251f; }
.actions .action-button { min-width: 0; min-height: 0; padding: .15cqw; gap: 0; border-radius: .38cqw; font-size: .91cqw; line-height: 1.1; white-space: nowrap; }
.action-button.primary:not(:disabled) { color: var(--gold); border-color: var(--gold); background: #12503e; }
.execution-details { max-width: 1700px; margin: 0 auto; padding: 12px 20px 20px; color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
.execution-status, .metrics, .review-actions { display: flex; align-items: center; justify-content: center; flex-wrap: wrap; gap: 12px; }
.trace-id { margin-left: auto; }
.error-message {
  margin-top: 14px;
  padding: 16px;
  background: #361416;
  border: 1px solid #ff5252;
  border-radius: 8px;
  color: #ffd0d0;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.6;
}
.supervision { margin: 15px 0; padding: 18px; border: 1px solid var(--gold); border-radius: 8px; color: #e7f3ec; background: #06251d; }
.supervision h2 { font-size: 17px; color: var(--gold); font-weight: 500; }
.blocked-field { padding: 12px; margin: 10px 0; background: #021713; overflow-wrap: anywhere; }
.blocked-field small { color: var(--gold); }
.review-actions .action-button { min-height: 40px; padding: 8px 18px; font-size: 14px; border-radius: 6px; }
.metrics { margin-top: 15px; }
.metrics strong { color: var(--neon); font-weight: 500; }
.workflow-1 { left: 6.263345%; top: 8.428030%; width: 16.797153%; height: 4.071970%; }
.workflow-2 { left: 6.263345%; top: 12.878788%; width: 16.797153%; height: 3.882576%; }
.workflow-3 { left: 6.263345%; top: 17.140152%; width: 16.797153%; height: 3.787879%; }
.workflow-4 { left: 6.263345%; top: 21.306818%; width: 16.797153%; height: 3.882576%; }
.workflow-5 { left: 6.263345%; top: 25.473485%; width: 16.797153%; height: 3.977273%; }
.workflow-6 { left: 6.263345%; top: 29.924242%; width: 16.797153%; height: 4.166667%; }
.capabilities { left: 78.647687%; top: 14.488636%; width: 16.512456%; height: 19.981061%; }
.template-upload { left: 7.544484%; top: 65.814394%; width: 21.067616%; height: 5.397727%; }
.template-summary { left: 3.558719%; top: 71.401515%; width: 28.469751%; height: 3.598485%; }
.sources-upload { left: 38.861210%; top: 65.814394%; width: 21.067616%; height: 5.397727%; }
.sources-summary { left: 35.587189%; top: 71.401515%; width: 26.832740%; height: 3.598485%; }
.diagnostics { left: 68.612100%; top: 64.393939%; width: 25.836299%; height: 11.174242%; }
.instructions { left: 32.740214%; top: 78.125000%; width: 63.487544%; height: 7.575758%; }
.actions { left: 33.594306%; top: 89.299242%; width: 32.455516%; height: 4.450758%; }
</style>
