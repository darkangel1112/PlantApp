"""Státusz badge-ek és színek a Streamlit UI-hoz."""

STATUS_CONFIG = {
    'done':           {'color': '#22c55e', 'label': '✅ Kész',          'bg': '#052e16'},
    'pending':        {'color': '#f59e0b', 'label': '⏳ Várakozik',     'bg': '#451a03'},
    'in_progress':    {'color': '#3b82f6', 'label': '🔄 Folyamatban',   'bg': '#1e3a5f'},
    'failed':         {'color': '#ef4444', 'label': '❌ Hibás',          'bg': '#450a0a'},
    'retry_pending':  {'color': '#f97316', 'label': '🔁 Újrapróbál',    'bg': '#431407'},
    'done_duplicate': {'color': '#8b5cf6', 'label': '♊ Duplikát',       'bg': '#2e1065'},
    'cancelled':      {'color': '#6b7280', 'label': '⏹ Megszakítva',    'bg': '#1f2937'},
    'completed':      {'color': '#22c55e', 'label': '✅ Befejezve',     'bg': '#052e16'},
    'running':        {'color': '#3b82f6', 'label': '🔄 Fut',           'bg': '#1e3a5f'},
    'idle':           {'color': '#6b7280', 'label': '💤 Inaktív',       'bg': '#1f2937'},
}

_FALLBACK = {'color': '#6b7280', 'label': '❓ Ismeretlen', 'bg': '#374151'}


def get_status_badge_html(status: str) -> str:
    cfg = STATUS_CONFIG.get(status or '', _FALLBACK)
    cfg['label_text'] = cfg['label']
    return (
        f'<span style="'
        f'background:{cfg["bg"]};'
        f'color:{cfg["color"]};'
        f'border:1px solid {cfg["color"]};'
        f'border-radius:12px;'
        f'padding:2px 10px;'
        f'font-size:0.82em;'
        f'font-weight:600;'
        f'white-space:nowrap;'
        f'">{cfg["label"]}</span>'
    )


def get_status_emoji(status: str) -> str:
    emojis = {
        'done': '✅', 'pending': '⏳', 'in_progress': '🔄',
        'failed': '❌', 'retry_pending': '🔁', 'done_duplicate': '♊',
        'cancelled': '⏹', 'completed': '✅', 'running': '🔄', 'idle': '💤',
    }
    return emojis.get(status or '', '❓')


def get_status_color(status: str) -> str:
    return STATUS_CONFIG.get(status or '', _FALLBACK)['color']
