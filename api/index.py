import sys
import json
import os
from datetime import datetime
from flask import jsonify, request


try:
    from upstash_redis import Redis
    kv = Redis(
        url=os.environ.get("UPSTASH_REDIS_REST_URL"),
        token=os.environ.get("UPSTASH_REDIS_REST_TOKEN"),
    )
except Exception:
    kv = None


sys.path.append("..")
from app_externo import app as application


WEBHOOK_KEY = (os.environ.get("WEBHOOK_KEY") or "").strip()
SYNC_TTL_SECONDS = int((os.environ.get("SYNC_TTL_SECONDS") or "3600").strip() or "3600")


def validar_key(req):
    if not WEBHOOK_KEY:
        return False
    return (req.headers.get("x-api-key") or "").strip() == WEBHOOK_KEY


def _auth_or_401():
    if not WEBHOOK_KEY:
        return jsonify({"success": False, "message": "WEBHOOK_KEY no configurada"}), 500
    if not validar_key(request):
        return jsonify({"success": False, "message": "No autorizado"}), 401
    return None


def _now_iso():
    return datetime.utcnow().isoformat() + "Z"


def _kv_set_json(key, data):
    if kv is None:
        raise RuntimeError("vercel_kv no disponible. Instala dependencia y configura KV en Vercel.")
    kv.set(key, json.dumps(data), ex=SYNC_TTL_SECONDS)


def _kv_get_json(key):
    if kv is None:
        raise RuntimeError("vercel_kv no disponible. Instala dependencia y configura KV en Vercel.")
    raw = kv.get(key)
    if not raw:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="ignore")
    if isinstance(raw, str):
        return json.loads(raw)
    return raw


def _kv_delete(key):
    if kv is None:
        raise RuntimeError("vercel_kv no disponible. Instala dependencia y configura KV en Vercel.")
    kv.delete(key)

# ======================== ENDPOINTS PARA SINCRONIZACION CON SERVIDOR LOCAL ========================

@application.route('/api/webhooks/validacion_recibida', methods=['POST'])
def webhook_validacion_recibida():
    """
    Recibe validaciones desde app.py (local) y las almacena.
    Vercel KV Store actúa como buzón compartido.
    """
    try:
        auth_error = _auth_or_401()
        if auth_error:
            return auth_error

        data = request.get_json(silent=True) or {}
        boleta_id = data.get('boleta_id')
        source = str(data.get('source') or 'local').strip().lower()
        
        if not boleta_id:
            return jsonify({'success': False, 'message': 'boleta_id requerido'}), 400

        if source != 'local':
            return jsonify({'success': True, 'message': f'Ignorado por source={source}', 'data': None})
        
        validacion_data = {
            'boleta_id': boleta_id,
            'validaciones': data.get('validaciones', {}),
            'timestamp': _now_iso(),
            'source': 'local',
            'origen': 'local_app'
        }
        
        # Estructura recomendada: estado completo + último cambio.
        _kv_set_json(f"boleta:{boleta_id}", validacion_data)
        _kv_set_json(f"cambios:{boleta_id}", validacion_data)
        
        return jsonify({'success': True, 'message': 'Validación recibida', 'data': validacion_data})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


@application.route('/api/webhooks/validacion_local/<int:boleta_id>', methods=['GET'])
def webhook_obtener_validacion_local(boleta_id):
    """
    DMAExterno obtiene validaciones que envió app.py local.
    Verifica si hay algo nuevo en el KV Store.
    """
    try:
        auth_error = _auth_or_401()
        if auth_error:
            return auth_error

        validacion_data = _kv_get_json(f"boleta:{boleta_id}")
        if validacion_data:
            return jsonify({'success': True, 'data': validacion_data})
        
        return jsonify({'success': True, 'data': None, 'message': 'Sin cambios'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


@application.route('/api/webhooks/cambio_dmaexterno', methods=['POST'])
def webhook_cambio_dmaexterno():
    """
    DMAExterno envía cambios a Vercel KV Store.
    app.py local luego consulta aquí.
    """
    try:
        auth_error = _auth_or_401()
        if auth_error:
            return auth_error

        data = request.get_json(silent=True) or {}
        boleta_id = data.get('boleta_id')
        source = str(data.get('source') or 'dmaexterno').strip().lower()
        
        if not boleta_id:
            return jsonify({'success': False, 'message': 'boleta_id requerido'}), 400

        if source != 'dmaexterno':
            return jsonify({'success': True, 'message': f'Ignorado por source={source}', 'data': None})
        
        cambio_data = {
            'boleta_id': boleta_id,
            'cambios': data.get('cambios', {}),
            'timestamp': _now_iso(),
            'source': 'dmaexterno',
            'origen': 'dmaexterno'
        }
        
        _kv_set_json(f"boleta:{boleta_id}", cambio_data)
        _kv_set_json(f"cambios:{boleta_id}", cambio_data)
        
        return jsonify({'success': True, 'message': 'Cambio registrado', 'data': cambio_data})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


@application.route('/api/webhooks/cambio_dmaexterno/<int:boleta_id>', methods=['GET'])
def webhook_obtener_cambio_dmaexterno(boleta_id):
    """
    app.py local obtiene cambios que hizo DMAExterno en Vercel.
    """
    try:
        auth_error = _auth_or_401()
        if auth_error:
            return auth_error

        cambio_data = _kv_get_json(f"cambios:{boleta_id}")
        if cambio_data:
            if str(request.args.get('consume') or '0') == '1':
                _kv_delete(f"cambios:{boleta_id}")
            return jsonify({'success': True, 'data': cambio_data})
        
        return jsonify({'success': True, 'data': None, 'message': 'Sin cambios'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

# ===================================================================================================

# Vercel expects 'app' or 'application' as the entrypoint
app = application
