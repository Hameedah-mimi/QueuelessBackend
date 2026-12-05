from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.template import Context, Template
from django.utils import timezone

_API_HOME_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>QueueLess API · Backend Portal</title>
  <style>
    :root {
      --navy-deep: #0b1f33;
      --navy: #102a43;
      --teal: #0f766e;
      --teal-bright: #14b8a6;
      --teal-soft: #5eead4;
      --text: #f8fafc;
      --muted: #94a3b8;
      --border: rgba(255, 255, 255, 0.10);
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at top right, #134e4a 0%, var(--navy-deep) 48%, #071524 100%);
      color: var(--text);
      min-height: 100vh;
      line-height: 1.55;
      padding: 28px 18px 48px;
    }

    .container { max-width: 1040px; margin: 0 auto; }

    .topbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      margin-bottom: 28px;
    }

    .brand { display: flex; align-items: center; gap: 12px; }

    .logo-badge {
      width: 42px;
      height: 42px;
      border-radius: 12px;
      background: linear-gradient(135deg, var(--teal-bright), var(--teal));
      display: grid;
      place-items: center;
      font-weight: 900;
      font-size: 20px;
      color: #06211f;
      box-shadow: 0 10px 25px rgba(20, 184, 166, 0.25);
    }

    .brand-title { font-size: 18px; font-weight: 800; letter-spacing: -0.02em; }
    .brand-sub { font-size: 12px; color: var(--muted); }

    .status-pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 7px 14px;
      border-radius: 999px;
      background: rgba(16, 185, 129, 0.12);
      border: 1px solid rgba(52, 211, 153, 0.3);
      color: #6ee7b7;
      font-size: 12px;
      font-weight: 700;
    }

    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #34d399;
      box-shadow: 0 0 0 4px rgba(52, 211, 153, 0.22);
    }

    .hero {
      background: rgba(16, 42, 67, 0.78);
      backdrop-filter: blur(12px);
      border: 1px solid var(--border);
      border-radius: 24px;
      padding: 32px;
      margin-bottom: 24px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.25);
    }

    .eyebrow {
      font-size: 11px;
      font-weight: 800;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      color: var(--teal-soft);
      margin-bottom: 10px;
    }

    .hero h1 {
      font-size: clamp(26px, 4vw, 38px);
      font-weight: 900;
      letter-spacing: -0.03em;
      margin-bottom: 10px;
    }

    .hero p {
      color: #cbd5e1;
      max-width: 660px;
      font-size: 15px;
      margin-bottom: 24px;
    }

    .actions { display: flex; flex-wrap: wrap; gap: 12px; }

    .btn {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 12px 20px;
      border-radius: 12px;
      font-size: 13.5px;
      font-weight: 700;
      text-decoration: none;
      transition: transform 0.15s ease, background 0.15s ease;
    }

    .btn:hover { transform: translateY(-1px); }

    .btn-primary {
      background: linear-gradient(135deg, var(--teal-bright), var(--teal));
      color: #ffffff;
      box-shadow: 0 10px 25px rgba(15, 118, 110, 0.35);
    }

    .btn-secondary {
      background: rgba(255, 255, 255, 0.07);
      border: 1px solid var(--border);
      color: #f1f5f9;
    }

    .btn-secondary:hover { background: rgba(255, 255, 255, 0.12); }

    .meta-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 12px;
      margin-bottom: 24px;
    }

    .meta-card {
      background: rgba(19, 49, 77, 0.55);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 16px 18px;
    }

    .meta-label {
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--muted);
      font-weight: 700;
      margin-bottom: 4px;
    }

    .meta-value { font-size: 15px; font-weight: 800; color: #ffffff; }

    .section-title {
      font-size: 13px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.1em;
      color: var(--teal-soft);
      margin-bottom: 14px;
    }

    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
      gap: 14px;
    }

    .card {
      background: rgba(16, 42, 67, 0.65);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 20px;
    }

    .card h3 { font-size: 15px; font-weight: 800; margin-bottom: 6px; color: #ffffff; }
    .card p { font-size: 12.5px; color: var(--muted); margin-bottom: 14px; }

    .endpoint-list { list-style: none; display: flex; flex-direction: column; gap: 7px; }

    .endpoint-list li {
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11.5px;
      color: var(--teal-soft);
      background: rgba(7, 21, 36, 0.55);
      border: 1px solid rgba(255, 255, 255, 0.06);
      padding: 6px 10px;
      border-radius: 8px;
      word-break: break-all;
    }

    footer {
      margin-top: 28px;
      text-align: center;
      font-size: 12px;
      color: var(--muted);
    }

    @media (max-width: 600px) { .hero { padding: 22px; } }
  </style>
</head>
<body>
  <div class="container">
    <header class="topbar">
      <div class="brand">
        <div class="logo-badge">Q</div>
        <div>
          <div class="brand-title">QueueLess API</div>
          <div class="brand-sub">Skip the queue · Backend Services</div>
        </div>
      </div>
      <div class="status-pill">
        <span class="dot"></span>
        <span>All Systems Operational</span>
      </div>
    </header>

    <section class="hero">
      <div class="eyebrow">REST API v1 · {{ env_label }}</div>
      <h1>QueueLess Core Backend</h1>
      <p>
        Unified appointment scheduling, real-time queue management, business
        messaging, Brevo email alerts, and Firebase push notifications powering
        QueueLess Web and Mobile.
      </p>
      <div class="actions">
        <a href="/api/docs/" class="btn btn-primary">Explore API Docs (Swagger)</a>
        <a href="/admin/" class="btn btn-secondary">Admin Console</a>
        <a href="/api/schema/" class="btn btn-secondary">OpenAPI Schema</a>
        <a href="/health/" class="btn btn-secondary">Health JSON</a>
        {% if frontend_url %}
        <a href="{{ frontend_url }}" class="btn btn-secondary">Open Web App</a>
        {% endif %}
      </div>
    </section>

    <section class="meta-grid">
      <div class="meta-card">
        <div class="meta-label">Version</div>
        <div class="meta-value">v1.0.0</div>
      </div>
      <div class="meta-card">
        <div class="meta-label">Environment</div>
        <div class="meta-value">{{ env_label }}</div>
      </div>
      <div class="meta-card">
        <div class="meta-label">Timezone</div>
        <div class="meta-value">{{ timezone_name }}</div>
      </div>
      <div class="meta-card">
        <div class="meta-label">Server Time</div>
        <div class="meta-value">{{ server_time }}</div>
      </div>
    </section>

    <div class="section-title">Core API Modules</div>
    <section class="grid">
      <div class="card">
        <h3>Authentication &amp; Profiles</h3>
        <p>Firebase ID token sync, user profiles, and workspace switching.</p>
        <ul class="endpoint-list">
          <li>POST /api/v1/auth/firebase/</li>
          <li>GET  /api/v1/auth/me/</li>
        </ul>
      </div>

      <div class="card">
        <h3>Organizations &amp; Catalog</h3>
        <p>Business discovery, services, specialists, and operating hours.</p>
        <ul class="endpoint-list">
          <li>GET  /api/v1/organizations/</li>
          <li>POST /api/v1/manage/organizations/</li>
        </ul>
      </div>

      <div class="card">
        <h3>Bookings &amp; Live Queue</h3>
        <p>Slot availability, reservations, status updates, and reminders.</p>
        <ul class="endpoint-list">
          <li>GET  /api/v1/appointments/</li>
          <li>GET  /api/v1/services/{id}/availability/</li>
        </ul>
      </div>

      <div class="card">
        <h3>Messenger, Alerts &amp; Care</h3>
        <p>Direct customer-business chat, FCM push tokens, contact, and reports.</p>
        <ul class="endpoint-list">
          <li>GET  /api/v1/chat/conversations/</li>
          <li>GET  /api/v1/notifications/</li>
          <li>POST /api/v1/contact/</li>
        </ul>
      </div>
    </section>

    <footer>
      QueueLess Platform &middot; Django REST Framework &middot; Firebase &amp; Brevo Connected
    </footer>
  </div>
</body>
</html>
"""

_404_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>404 · QueueLess API</title>
  <style>
    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #0b1f33;
      color: #f8fafc;
      padding: 24px;
    }
    .box {
      max-width: 440px;
      width: 100%;
      background: #102a43;
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: 22px;
      padding: 32px;
      text-align: center;
    }
    .code { font-size: 48px; font-weight: 900; color: #5eead4; margin-bottom: 6px; }
    h1 { font-size: 20px; margin: 0 0 8px; }
    p { color: #94a3b8; font-size: 14px; margin: 0 0 22px; }
    a {
      display: inline-block;
      background: #0f766e;
      color: #fff;
      text-decoration: none;
      font-weight: 700;
      font-size: 13.5px;
      padding: 11px 18px;
      border-radius: 10px;
    }
  </style>
</head>
<body>
  <div class="box">
    <div class="code">404</div>
    <h1>Endpoint not found</h1>
    <p>That route doesn't exist on the QueueLess API server.</p>
    <a href="/">Go to API Portal</a>
  </div>
</body>
</html>
"""


def api_home(request):
    now = timezone.localtime(timezone.now())
    context = Context(
        {
            "env_label": "Development" if settings.DEBUG else "Production",
            "timezone_name": settings.TIME_ZONE,
            "server_time": now.strftime("%d %b %Y · %I:%M %p"),
            "frontend_url": getattr(settings, "FRONTEND_URL", ""),
        }
    )
    html = Template(_API_HOME_HTML).render(context)
    return HttpResponse(html)


def health_check(request):
    return JsonResponse(
        {
            "status": "ok",
            "service": "QueueLess API",
            "version": "1.0.0",
            "timestamp": timezone.now().isoformat(),
        }
    )


def custom_404(request, exception=None):
    if request.path.startswith("/api/"):
        return JsonResponse(
            {"detail": "Not found.", "path": request.path},
            status=404,
        )
    return HttpResponse(_404_HTML, status=404)