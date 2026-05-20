# Sincronización en Vercel con KV Store

## Arquitectura

```
app.py (local)
    ↓
POST /api/webhooks/validacion_recibida
    ↓
Vercel KV Store (buzón compartido)
    ↓
DMAExterno (Vercel) 
GET /api/webhooks/validacion_local/<boleta_id>
```

## Configuración Requerida

### 1. En Vercel Dashboard

1. Ve a tu proyecto DMAExterno en [https://vercel.com](https://vercel.com)
2. **Settings** → **Storage** → **Create Database** → **Vercel KV**
3. Acepta y espera a que se cree
4. Vercel automáticamente añade estas variables de entorno:
   - `KV_URL`
   - `KV_REST_API_URL`
   - `KV_REST_API_TOKEN`
   - `KV_REST_API_READ_ONLY_TOKEN`

### 2. Instalar paquete Python (si usas KV localmente)

```bash
pip install vercel-kv
```

### 3. En tu archivo `.env` (DMAExterno)

```bash
VERCEL_APP_URL=https://tu-app-dmaexterno.vercel.app
MAIN_API_BASE_URL=http://10.42.69.41:5000
DMA_EXTERNO_SECRET=clave_secreta_aqui
WEBHOOK_KEY=clave_larga_compartida_entre_local_y_vercel
SYNC_TTL_SECONDS=3600
DMAEXTERNO_USERS=[...]
```

### 4. En tu archivo `.env` (app.py local)

```bash
VERCEL_APP_URL=https://tu-app-dmaexterno.vercel.app
WEBHOOK_KEY=clave_larga_compartida_entre_local_y_vercel
```

## Flujo de Datos

### Cuando app.py (local) valida una boleta:

1. Actualiza su BD local
2. Hace `POST /api/webhooks/validacion_recibida` a Vercel
3. Vercel almacena en KV Store con TTL: `boleta:{boleta_id}` y `cambios:{boleta_id}`
4. DMAExterno puede leer: `GET /api/webhooks/validacion_local/{boleta_id}`

### Cuando DMAExterno valida una boleta:

1. Actualiza su sesión local
2. Hace `POST /api/webhooks/cambio_dmaexterno` a Vercel
3. Vercel almacena en KV Store con TTL: `boleta:{boleta_id}` y `cambios:{boleta_id}`
4. app.py puede leer: `GET /api/webhooks/cambio_dmaexterno/{boleta_id}`

## Seguridad y anti-loop

- Todos los webhooks piden header `x-api-key`.
- La llave se valida contra `WEBHOOK_KEY`.
- Cada mensaje incluye `source`.
- El backend ignora mensajes con source incorrecto para evitar loop infinito.

## Polling recomendado

- No uses 1 segundo.
- Usa 10 a 30 segundos.
- Valor sugerido para producción: 15 segundos.

## Estado actual

- `api/index.py`: implementado con KV + TTL + seguridad + source.
- `app_externo.py`: implementado envío de cambios a webhook con `x-api-key`.
- `app.py`: implementado envío de validaciones a webhook con `x-api-key` y `source=local`.

## Próximos Pasos

1. Crear y vincular Vercel KV desde el Dashboard.
2. Definir variables en Vercel: `WEBHOOK_KEY`, `SYNC_TTL_SECONDS`.
3. Definir en local: `VERCEL_APP_URL`, `WEBHOOK_KEY`.
4. Verificar con prueba real ida y vuelta.

## Test Rápido

1. Sube DMAExterno a Vercel: `vercel deploy`
2. Copia la URL pública
3. Pon en tu `.env` local: `VERCEL_APP_URL=<esa_url>`
4. Valida una boleta desde app.py
5. Verifica en Vercel Dashboard → Storage → KV que aparezca `boleta:{id}` o `cambios:{id}`

## Limitaciones

- **KV Store gratis**: 10,000 operaciones/mes (suficiente para validaciones)
- **TTL**: Las claves expiran en 1 hora (configurable)
- **No es real-time**: Usa polling (consulta cada 10-30 segundos)

## Si necesitas Real-Time

Considera **Supabase** (Opción B) en lugar de KV Store.
