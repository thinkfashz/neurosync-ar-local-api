# NeuroSync AR Local API

Webapp local conectada a la bóveda Obsidian Fabrick-Hermes mediante FastAPI.

## Ejecutar

```bash
cd /sdcard/Documents/Fabrick/Fabrick-Hermes/03_webapps/neurosync-ar-local-api
bash start_neurosync.sh
```

URL de previsualización:

http://127.0.0.1:8765/

## NeuroSync V3.5.1 app gestual

Cambios principales:

- Dos barras laterales:
  - Izquierda: lectura, estado de cámara, gesto y comandos rápidos.
  - Derecha: acciones, categorías, modo app e instalación PWA.
- Gestos táctiles:
  - Deslizar desde el borde izquierdo hacia la derecha abre el menú izquierdo.
  - Deslizar desde el borde derecho hacia la izquierda abre el menú derecho.
  - Deslizamiento contrario cierra el menú opuesto.
- Loader de conexiones con estados OK/FALLO para servidor, grafo, cámara/mano y PWA.
- PWA instalable en Android desde Chrome: botón Instalar o menú “Agregar a pantalla principal”.
- Control por cámara/mano solo para neuronas/zoom/selección, con dibujo holográfico más liviano y centrado abajo para no obstruir neuronas.
- Eliminados comandos de voz y dependencias STT locales.

## Endpoints REST

- `GET /api/health` estado del servicio.
- `GET /api/vault-graph` grafo de notas Markdown de la bóveda.
- `GET /api/notes/{title}` detalle/previsualización de una nota.
- `GET /api/agent/status` estado básico del entorno Fabrick/Hermes.
- `GET /manifest.json` manifiesto PWA.
- `GET /service-worker.js` service worker PWA.

## Cámara

Chrome/Android permite `getUserMedia` en `localhost`/`127.0.0.1`. Abre:

http://127.0.0.1:8765/

No uses `file://`.

## Launcher integrado al agente

```bash
/data/user/0/com.hermesagent.android/files/home/FabrickAgentVault/activar_neurosync_ar.sh
```
