import json
import os
from functools import wraps
from threading import Thread

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template, request, session, url_for


load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("DMA_EXTERNO_SECRET", "dma-externo-dev-secret")

MAIN_API_BASE_URL = os.environ.get("MAIN_API_BASE_URL", "http://10.42.69.41:5000").rstrip("/")
MAIN_API_KEY = (os.environ.get("DMA_MOBILE_API_KEY") or "").strip()
VERCEL_APP_URL = (os.environ.get("VERCEL_APP_URL") or "").strip().rstrip("/")
WEBHOOK_KEY = (os.environ.get("WEBHOOK_KEY") or "").strip()
REQUEST_TIMEOUT = 25


def _cargar_usuarios():
    raw = os.environ.get("DMAEXTERNO_USERS", "").strip()
    if not raw:
        return []  # Sin .env configurado, nadie puede entrar

    try:
        parsed = json.loads(raw)
    except Exception:
        return []

    usuarios = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        username = str(item.get("username") or "").strip()
        password = str(item.get("password") or "").strip()
        departamento = str(item.get("departamento") or "").strip()
        if username and password and departamento:
            usuarios.append({
                "username": username,
                "password": password,
                "departamento": departamento,
            })
    return usuarios


USUARIOS = _cargar_usuarios()

# Permisos por departamento.
# centros: lista de centros de costos permitidos para validar val_dep, o None = sin restricción.
PERMISOS_POR_DEPARTAMENTO = {
    "Calidad":       {"campos": ["val_com"],  "centros": None},
    "Manufactura":   {"campos": ["val_dep"],  "centros": ["280006"]},
    "Mantenimiento": {"campos": ["val_dep"],  "centros": ["280005"]},
    "Producción":    {"campos": ["val_dep"],  "centros": ["280014", "280018", "280020", "280016"]},
}


def _permisos_usuario(departamento):
    return PERMISOS_POR_DEPARTAMENTO.get(departamento, {"campos": [], "centros": []})


def _headers_main_api():
    headers = {"Content-Type": "application/json"}
    if MAIN_API_KEY:
        headers["X-DMA-API-KEY"] = MAIN_API_KEY
    return headers


def _headers_webhook():
    headers = {"Content-Type": "application/json"}
    if WEBHOOK_KEY:
        headers["x-api-key"] = WEBHOOK_KEY
    return headers


def _enviar_cambio_a_vercel(boleta_id, cambios):
    if not VERCEL_APP_URL:
        return

    def _post_async():
        try:
            payload = {
                "boleta_id": boleta_id,
                "cambios": cambios,
                "source": "dmaexterno",
            }
            requests.post(
                f"{VERCEL_APP_URL}/api/webhooks/cambio_dmaexterno",
                headers=_headers_webhook(),
                json=payload,
                timeout=8,
            )
        except Exception as e:
            print(f"[DMAExterno] No se pudo enviar cambio a Vercel: {e}")

    Thread(target=_post_async, daemon=True).start()


def _publicar_cambio_bridge(boleta_id, cambios):
    """
    Publica un cambio en el webhook para modo puente cuando el API local no es alcanzable.
    """
    if not VERCEL_APP_URL:
        return False, "VERCEL_APP_URL no configurada"

    try:
        payload = {
            "boleta_id": boleta_id,
            "cambios": cambios,
            "source": "dmaexterno",
        }
        resp = requests.post(
            f"{VERCEL_APP_URL}/api/webhooks/cambio_dmaexterno",
            headers=_headers_webhook(),
            json=payload,
            timeout=8,
        )
        data = resp.json() if resp.headers.get("Content-Type", "").startswith("application/json") else {}
        if resp.status_code < 400 and data.get("success"):
            return True, "Cambio enviado al puente Vercel"
        return False, data.get("message") or f"Webhook devolvió HTTP {resp.status_code}"
    except Exception as e:
        return False, str(e)


def _usuario_actual():
    return {
        "username": session.get("username"),
        "departamento": session.get("departamento"),
    }


def login_requerido(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("username"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)

    return wrapper


def api_login_requerido(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("username"):
            return jsonify({"success": False, "message": "No autenticado"}), 401
        return fn(*args, **kwargs)

    return wrapper


@app.route("/")
def index():
    if session.get("username"):
        return redirect(url_for("historial"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        username = str(request.form.get("username") or "").strip()
        password = str(request.form.get("password") or "").strip()

        user = next(
            (u for u in USUARIOS if u["username"] == username and u["password"] == password),
            None,
        )

        if not user:
            error = "Usuario o contraseña inválidos"
        else:
            session["username"] = user["username"]
            session["departamento"] = user["departamento"]
            return redirect(url_for("historial"))

    return render_template("login_externo.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/historial")
@login_requerido
def historial():
    user = _usuario_actual()
    permisos = _permisos_usuario(user["departamento"])
    return render_template(
        "historial_externo.html",
        usuario=user,
        campos_permitidos=permisos["campos"],
        centros_permitidos=permisos["centros"],  # None = sin restricción de centro
    )


@app.route("/api/boletas", methods=["GET"])
@api_login_requerido
def api_boletas():
    try:
        params = {
            "offset": request.args.get("offset", 0),
            "limit": request.args.get("limit", 20),
            "tipo": request.args.get("tipo", ""),
            "linea": request.args.get("linea", ""),
            "q": request.args.get("q", ""),
        }

        response = requests.get(
            f"{MAIN_API_BASE_URL}/api/sincronizar_boletas_externas",
            headers=_headers_main_api(),
            params=params,
            timeout=REQUEST_TIMEOUT,
        )
        try:
            payload = response.json()
        except Exception:
            payload = {"success": False, "message": f"Respuesta no-JSON del servidor ({response.status_code}): {response.text[:300]}"}
        return jsonify(payload), response.status_code
    except requests.exceptions.ConnectionError as e:
        url = f"{MAIN_API_BASE_URL}/api/sincronizar_boletas_externas"
        return jsonify({"success": False, "message": f"No se pudo conectar con el servidor principal en {url}. Verifica que esté corriendo y que MAIN_API_BASE_URL sea correcto. Detalle: {str(e)}"}), 502
    except requests.exceptions.Timeout:
        return jsonify({"success": False, "message": f"El servidor principal no respondió a tiempo ({REQUEST_TIMEOUT}s). Puede estar sobrecargado."}), 504
    except Exception as e:
        return jsonify({"success": False, "message": f"Error inesperado consultando API principal: {str(e)}"}), 500


@app.route("/api/diagnostico", methods=["GET"])
@api_login_requerido
def api_diagnostico():
    """Prueba la conexion con el servidor principal y muestra el estado."""
    info = {"main_api_url": MAIN_API_BASE_URL, "api_key_configurada": bool(MAIN_API_KEY)}
    try:
        r = requests.get(
            f"{MAIN_API_BASE_URL}/api/sincronizar_boletas_externas",
            headers=_headers_main_api(),
            params={"offset": 0, "limit": 1},
            timeout=REQUEST_TIMEOUT,
        )
        info["status_http"] = r.status_code
        info["respuesta_ok"] = r.status_code == 200
        try:
            info["respuesta_json"] = r.json()
        except Exception:
            info["respuesta_texto"] = r.text[:500]
    except Exception as e:
        info["error"] = str(e)
        info["respuesta_ok"] = False
    return jsonify(info)


@app.route("/api/diagnostico_boleta/<int:boleta_id>", methods=["GET"])
@api_login_requerido
def api_diagnostico_boleta(boleta_id):
    """Devuelve datos actualizados de una sola boleta para refrescar los dots."""
    try:
        r = requests.get(
            f"{MAIN_API_BASE_URL}/api/sincronizar_boleta_externa/{boleta_id}",
            headers=_headers_main_api(),
            timeout=REQUEST_TIMEOUT,
        )
        data = r.json()
        boleta = data.get("boleta") or {}
        return jsonify({"success": True, "boleta": boleta}), 200
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@app.route("/api/boleta/<int:boleta_id>/validar", methods=["POST"])
@api_login_requerido
def api_validar_boleta(boleta_id):
    user = _usuario_actual()
    permisos = _permisos_usuario(user["departamento"])
    campos_perm = permisos["campos"]
    centros_perm = permisos["centros"]  # None = sin restricción

    data = request.get_json(silent=True) or {}
    campo = str(data.get("campo") or "").strip()
    valor = int(data.get("valor", 1) or 1)

    if campo not in campos_perm:
        return jsonify({"success": False, "message": "Tu departamento no puede validar este campo"}), 403

    # Verificar restricción por centro de costos
    if centros_perm is not None:
        try:
            r = requests.get(
                f"{MAIN_API_BASE_URL}/api/sincronizar_boleta_externa/{boleta_id}",
                headers=_headers_main_api(),
                timeout=REQUEST_TIMEOUT,
            )
            boleta_info = r.json().get("boleta") or {}
            centro = str(boleta_info.get("centro_costos") or "").strip()
            if centro not in [str(c) for c in centros_perm]:
                return jsonify({"success": False, "message": f"No tienes permiso para validar boletas del centro de costos {centro or '(sin centro)'}"}), 403
        except Exception as e:
            return jsonify({"success": False, "message": f"Error verificando permisos de centro: {str(e)}"}), 500

    payload = {
        "campo": campo,
        "valor": valor,
    }

    if "orden_compra" in data:
        payload["orden_compra"] = data.get("orden_compra")
    if "ordenes_detalles" in data:
        payload["ordenes_detalles"] = data.get("ordenes_detalles")
    if "recibidos_detalles" in data:
        payload["recibidos_detalles"] = data.get("recibidos_detalles")

    cambios = {campo: valor}
    if "orden_compra" in payload:
        cambios["orden_compra"] = payload.get("orden_compra")
    if "ordenes_detalles" in payload:
        cambios["ordenes_detalles"] = payload.get("ordenes_detalles")
    if "recibidos_detalles" in payload:
        cambios["recibidos_detalles"] = payload.get("recibidos_detalles")

    try:
        response = requests.post(
            f"{MAIN_API_BASE_URL}/api/sincronizar_boleta_externa/{boleta_id}",
            headers=_headers_main_api(),
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
        response_payload = response.json()

        # Reportar al puente en Vercel solo si la validacion principal fue exitosa.
        if response.status_code < 400 and response_payload.get("success"):
            _enviar_cambio_a_vercel(boleta_id, cambios)

        return jsonify(response_payload), response.status_code
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        ok, msg = _publicar_cambio_bridge(boleta_id, cambios)
        if ok:
            return jsonify({
                "success": True,
                "pendiente_sync_local": True,
                "message": "Servidor local no disponible; cambio enviado al puente Vercel",
            }), 202
        return jsonify({
            "success": False,
            "message": f"No se pudo validar en local ni en puente Vercel: {msg}",
        }), 502
    except Exception as e:
        return jsonify({"success": False, "message": f"Error enviando validacion: {str(e)}"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5055, debug=True)
