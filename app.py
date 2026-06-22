#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

VAULT_ROOT = Path('/sdcard/Documents/Fabrick/Fabrick-Hermes')
APP_ROOT = Path(__file__).resolve().parent
STATIC_ROOT = APP_ROOT / 'static'
WIKILINK_RE = re.compile(r'\[\[([^\]]+)\]\]')
FRONTMATTER_RE = re.compile(r'^---\s*\n.*?\n---\s*\n', re.S)

CATEGORY_RULES = [
    ('clientes', 'Clientes', 0x1D4ED8, ('cliente', 'clientes', 'lead', 'prospecto', 'contacto', 'crm', 'empresa', 'político', 'politico', 'constructora', 'odont', 'manicur', 'nails')),
    ('proyectos', 'Proyectos', 0x10B981, ('proyecto', 'proyectos', 'roadmap', 'demo', 'app', 'webapp', 'landing', 'tienda')),
    ('documentos', 'Documentos', 0xFACC15, ('documento', 'documentos', 'nota', 'brief', 'contrato', 'propuesta', 'reporte', 'export', 'readme')),
    ('automatizaciones', 'Automatizaciones', 0xA855F7, ('automatización', 'automatizacion', 'bot', 'telegram', 'pipeline', 'script', 'cron', 'agent', 'puente', 'workflow')),
    ('ia_local', 'IA Local', 0xEF4444, ('ia local', 'llm', 'hermes', 'vosk', 'modelo', 'neural', 'openclaw')),
    ('ventas', 'Ventas', 0xF97316, ('venta', 'ventas', 'checkout', 'pedido', 'precio', 'clp', 'whatsapp', 'cotización', 'cotizacion', 'reservas')),
]

app = FastAPI(title='NeuroSync AR Local API', version='1.0.0')
app.add_middleware(
    CORSMiddleware,
    allow_origins=['http://127.0.0.1:8765', 'http://localhost:8765'],
    allow_credentials=False,
    allow_methods=['GET', 'POST'],
    allow_headers=['*'],
)
app.mount('/static', StaticFiles(directory=str(STATIC_ROOT)), name='static')


def normalize_link(raw: str) -> str:
    target = raw.split('|', 1)[0].strip()
    target = target.split('#', 1)[0].strip()
    if target.endswith('.md'):
        target = target[:-3]
    if '/' in target:
        target = target.rsplit('/', 1)[-1]
    return target.strip()


def clean_snippet(text: str, limit: int = 190) -> str:
    text = FRONTMATTER_RE.sub('', text)
    text = re.sub(r'```.*?```', ' ', text, flags=re.S)
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'\[\[([^\]|]+)(?:\|[^\]]+)?\]\]', r'\1', text)
    text = re.sub(r'[#>*_`\-\[\]()]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return (text[:limit] + ('…' if len(text) > limit else '')) or 'Nota sin contenido visible.'


def categorize_note(title: str, rel_path: str, text: str) -> dict[str, Any]:
    haystack = f'{title} {rel_path} {clean_snippet(text, 500)}'.lower()
    best = None
    best_score = -1
    for key, label, color, words in CATEGORY_RULES:
        score = sum(2 if w in title.lower() else 1 for w in words if w in haystack)
        if score > best_score:
            best_score = score
            best = (key, label, color)
    if not best or best_score <= 0:
        folder = rel_path.split('/', 1)[0] if '/' in rel_path else rel_path
        if folder.startswith('02_'):
            best = ('proyectos', 'Proyectos', 0x10B981)
        elif folder.startswith('04_'):
            best = ('automatizaciones', 'Automatizaciones', 0xA855F7)
        elif folder.startswith('05_') or folder.startswith('07_'):
            best = ('documentos', 'Documentos', 0xFACC15)
        elif folder.startswith('03_'):
            best = ('proyectos', 'Proyectos', 0x10B981)
        elif folder.startswith('00_'):
            best = ('clientes', 'Clientes', 0x1D4ED8)
        else:
            best = ('ia_local', 'IA Local', 0xEF4444)
    key, label, color = best
    return {'category': key, 'category_label': label, 'color': color}


def category_summary(nodes: list[dict[str, Any]]) -> dict[str, int]:
    out = {key: 0 for key, *_ in CATEGORY_RULES}
    for node in nodes:
        key = node.get('category') or 'documentos'
        out[key] = out.get(key, 0) + 1
    return out


def derive_status_priority(path: Path, text: str, link_count: int) -> dict[str, Any]:
    low = text.lower()
    if any(w in low for w in ('urgente', 'bloqueado', 'error', 'fallo', 'pendiente crítico', 'critico')):
        status = 'requiere atención'
        priority = 'alta'
    elif any(w in low for w in ('pendiente', 'por hacer', 'todo', 'siguiente paso')):
        status = 'pendiente'
        priority = 'media'
    elif any(w in low for w in ('completado', 'listo', 'verificado', 'entregado', 'ok')):
        status = 'operativo'
        priority = 'normal'
    else:
        status = 'activo'
        priority = 'media' if link_count >= 4 else 'normal'
    return {'status': status, 'priority': priority}


def quick_actions_for(category: str) -> list[dict[str, str]]:
    base = [
        {'id': 'create_task', 'label': 'Crear tarea'},
        {'id': 'open_whatsapp', 'label': 'Abrir WhatsApp'},
        {'id': 'show_automations', 'label': 'Mostrar automatizaciones'},
        {'id': 'back', 'label': 'Volver'},
        {'id': 'close_panel', 'label': 'Cerrar panel'},
    ]
    if category == 'ventas':
        base.insert(1, {'id': 'create_quote', 'label': 'Crear cotización'})
    if category == 'clientes':
        base.insert(1, {'id': 'crm_followup', 'label': 'Seguimiento CRM'})
    if category == 'automatizaciones':
        base.insert(1, {'id': 'run_automation', 'label': 'Ejecutar automatización'})
    return base


def build_enterprise_dashboard(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, Any]:
    cats = category_summary(nodes)
    tasks = sum(1 for n in nodes if any(w in (n.get('snippet','') + n.get('title','')).lower() for w in ('tarea','pendiente','todo','siguiente')))
    crm = cats.get('clientes', 0)
    sales = cats.get('ventas', 0)
    projects = cats.get('proyectos', 0)
    docs = cats.get('documentos', 0)
    automations = cats.get('automatizaciones', 0)
    ai = cats.get('ia_local', 0)
    return {
        'clientes': crm,
        'ventas': sales,
        'proyectos': projects,
        'tareas': tasks,
        'facturacion': sales,
        'crm': crm,
        'sii': max(0, docs // 6),
        'documentos': docs,
        'ia': ai,
        'automatizaciones': automations,
        'connections': len(edges),
        'commercial_message': 'Un sistema operativo visual para gestionar negocios, clientes, automatizaciones y conocimiento desde un único entorno.',
    }


def complexity_meta(link_count: int) -> dict[str, Any]:
    if link_count <= 2:
        return {'complexity': 'green', 'color': 0x10B981}
    if link_count <= 5:
        return {'complexity': 'blue', 'color': 0x3B82F6}
    if link_count <= 10:
        return {'complexity': 'yellow', 'color': 0xFACC15}
    return {'complexity': 'red', 'color': 0xEF4444}


def iter_notes() -> list[Path]:
    ignored_dirs = {'.obsidian', '.trash', 'node_modules', '__pycache__'}
    notes: list[Path] = []
    for path in VAULT_ROOT.rglob('*.md'):
        if any(part in ignored_dirs for part in path.parts):
            continue
        if path.is_file():
            notes.append(path)
    return sorted(notes, key=lambda p: str(p.relative_to(VAULT_ROOT)).lower())


def build_graph() -> dict[str, Any]:
    nodes = []
    titles = set()
    for path in iter_notes():
        text = path.read_text(encoding='utf-8', errors='ignore')
        links: list[str] = []
        seen: set[str] = set()
        for match in WIKILINK_RE.finditer(text):
            link = normalize_link(match.group(1))
            if link and link not in seen:
                seen.add(link)
                links.append(link)
        meta = complexity_meta(len(links))
        rel = str(path.relative_to(VAULT_ROOT))
        title = path.stem
        category = categorize_note(title, rel, text)
        status_meta = derive_status_priority(path, text, len(links))
        meta.update(category)
        meta.update(status_meta)
        titles.add(title)
        nodes.append({
            'title': title,
            'description': clean_snippet(text, 280),
            'links': links,
            'snippet': clean_snippet(text),
            'path': rel,
            'modified': int(path.stat().st_mtime),
            'modified_iso': time.strftime('%Y-%m-%d %H:%M', time.localtime(path.stat().st_mtime)),
            'files': [rel],
            'automations': [a['label'] for a in quick_actions_for(category['category']) if 'automat' in a['id']],
            'quick_actions': quick_actions_for(category['category']),
            **meta,
        })
    edges = []
    seen_edges: set[tuple[str, str]] = set()
    for node in nodes:
        for target in node['links']:
            if target in titles:
                key = tuple(sorted((node['title'], target)))
                if key not in seen_edges:
                    seen_edges.add(key)
                    edges.append({'source': node['title'], 'target': target, 'type': 'wikilink'})

    # Muchas notas locales no usan todavía [[wikilinks]]. Para que el mapa sea
    # realmente navegable, generamos sinapsis suaves por cercanía de carpeta sin
    # modificar las notas originales de Obsidian.
    if not edges and len(nodes) > 1:
        by_folder: dict[str, list[dict[str, Any]]] = {}
        for node in nodes:
            folder = str(Path(node['path']).parent)
            by_folder.setdefault(folder, []).append(node)
        for folder_nodes in by_folder.values():
            folder_nodes = sorted(folder_nodes, key=lambda n: n['title'].lower())
            if len(folder_nodes) < 2:
                continue
            hub = folder_nodes[0]
            for node in folder_nodes[1:]:
                key = tuple(sorted((hub['title'], node['title'])))
                if key not in seen_edges:
                    seen_edges.add(key)
                    edges.append({'source': hub['title'], 'target': node['title'], 'type': 'folder'})
            for a, b in zip(folder_nodes, folder_nodes[1:]):
                key = tuple(sorted((a['title'], b['title'])))
                if key not in seen_edges:
                    seen_edges.add(key)
                    edges.append({'source': a['title'], 'target': b['title'], 'type': 'folder_sequence'})

    return {
        'ok': True,
        'generated_at': int(time.time()),
        'vault_root': str(VAULT_ROOT),
        'node_count': len(nodes),
        'edge_count': len(edges),
        'categories': category_summary(nodes),
        'enterprise_dashboard': build_enterprise_dashboard(nodes, edges),
        'nodes': nodes,
        'edges': edges,
    }


@app.get('/')
def index():
    return FileResponse(STATIC_ROOT / 'index.html')


@app.get('/manifest.json')
def manifest():
    return FileResponse(STATIC_ROOT / 'manifest.json', media_type='application/manifest+json')


@app.get('/service-worker.js')
def service_worker():
    return FileResponse(STATIC_ROOT / 'service-worker.js', media_type='application/javascript')


@app.get('/api/health')
def health():
    return {
        'ok': True,
        'service': 'neurosync-ar-local-api',
        'vault_root': str(VAULT_ROOT),
        'vault_exists': VAULT_ROOT.exists(),
        'camera_context': 'Use http://127.0.0.1:8765/ or http://localhost:8765/ so Chrome can request camera permission.',
        'local_controls': 'touch_and_text',
        'pwa': {'manifest': '/manifest.json', 'service_worker': '/service-worker.js'},
    }


@app.get('/api/vault-graph')
def vault_graph():
    if not VAULT_ROOT.exists():
        raise HTTPException(status_code=404, detail='Vault root not found')
    return JSONResponse(build_graph())


@app.get('/api/notes/{title}')
def note_detail(title: str):
    wanted = unquote(title)
    for path in iter_notes():
        if path.stem == wanted:
            text = path.read_text(encoding='utf-8', errors='ignore')
            return {
                'ok': True,
                'title': path.stem,
                'path': str(path.relative_to(VAULT_ROOT)),
                'snippet': clean_snippet(text, limit=420),
                'raw_preview': text[:1600],
            }
    raise HTTPException(status_code=404, detail='Note not found')



@app.get('/api/enterprise-dashboard')
def enterprise_dashboard():
    graph = build_graph()
    return {'ok': True, **graph['enterprise_dashboard']}


@app.post('/api/chat-command')
async def chat_command(request: Request):
    payload = await request.json()
    text = str(payload.get('text') or '').strip()
    low = text.lower()
    graph = build_graph()
    titles = [node['title'] for node in graph['nodes']]

    category = None
    for key, label, _color, words in CATEGORY_RULES:
        if key in low or label.lower() in low or any(w in low for w in words[:4]):
            category = key
            break

    matched = None
    for title in titles:
        if title.lower() in low:
            matched = title
            break
    if not matched:
        words = [w for w in re.sub(r'[^a-záéíóúñ0-9 ]+', ' ', low).split() if len(w) > 3]
        best = (0, None)
        for node in graph['nodes']:
            title = node['title']
            tlow = f"{title} {node.get('category_label','')} {node.get('path','')}".lower()
            score = sum(1 for w in words if w in tlow)
            if category and node.get('category') == category:
                score += 2
            if score > best[0]:
                best = (score, title)
        matched = best[1]

    action = 'chat'
    if any(k in low for k in ('ocultar barra', 'ocultar opciones', 'ocultar menú', 'ocultar menu', 'pantalla limpia', 'modo limpio')):
        action = 'hide_chrome'
    elif any(k in low for k in ('mostrar barra', 'mostrar opciones', 'mostrar menú', 'mostrar menu', 'ver opciones')):
        action = 'show_chrome'
    elif any(k in low for k in ('modo fluido', 'más fluido', 'mas fluido', 'mejor velocidad', 'subir fps', 'rendimiento')):
        action = 'performance_mode'
    elif any(k in low for k in ('mejor mapa', 'mapa conceptual', 'ordenar mapa', 'vista conceptual')):
        action = 'concept_map_mode'
    elif any(k in low for k in ('crear tarea', 'nueva tarea', 'agendar tarea')):
        action = 'create_task'
    elif any(k in low for k in ('abrir whatsapp', 'whatsapp')):
        action = 'open_whatsapp'
    elif any(k in low for k in ('volver', 'atrás', 'atras')):
        action = 'back'
    elif any(k in low for k in ('cerrar panel', 'ocultar panel')):
        action = 'close_panel'
    elif any(k in low for k in ('modo empresa', 'dashboard', 'empresa')):
        action = 'enterprise_mode'
    elif category and any(k in low for k in ('abrir', 'mostrar', 'filtrar', 'ver', 'cambiar')):
        action = 'filter_category'
    elif any(k in low for k in ('abrir', 'mostrar', 'selecciona', 'seleccionar', 'ver ', 'buscar')):
        action = 'show_note'
    elif any(k in low for k in ('cerrar', 'ocultar', 'limpiar')):
        action = 'clear'
    elif any(k in low for k in ('acercar', 'expandir', 'zoom in', 'agrandar')):
        action = 'zoom_in'
    elif any(k in low for k in ('alejar', 'minimizar', 'zoom out', 'reducir')):
        action = 'zoom_out'
    elif any(k in low for k in ('rotar', 'girar', 'mover')):
        action = 'rotate'

    label = next((lbl for key, lbl, *_ in CATEGORY_RULES if key == category), None)
    return {
        'ok': True,
        'text': text,
        'action': action,
        'category': category,
        'category_label': label,
        'matched_title': matched,
        'offline_intent_engine': True,
        'reply': (
            f'Filtro local: {label}.' if action == 'filter_category' and label else
            f'Comando local recibido: {action}. ' + (f'Neurona sugerida: {matched}.' if matched else 'No detecté una neurona exacta.')
        ),
    }


@app.get('/api/agent/status')
def agent_status():
    bridge_pid = Path('/data/user/0/com.hermesagent.android/files/home/FabrickAgentVault/telegram/bridge.pid')
    return {
        'ok': True,
        'agent': 'Fabrick/Hermes local agent',
        'vault_root': str(VAULT_ROOT),
        'telegram_bridge_pid_file': str(bridge_pid),
        'telegram_bridge_pid_file_exists': bridge_pid.exists(),
        'rest_preview_url': 'http://127.0.0.1:8765/',
    }
