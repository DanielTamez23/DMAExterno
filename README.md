# DMAExterno

Mini interfaz externa para historial de boletas y validaciones por departamento.

## 1) Preparacion

1. Crear entorno virtual (opcional).
2. Instalar dependencias:

```bash
pip install -r requirements.txt
```

3. Copiar `.env.example` a `.env` y ajustar valores.

## 2) Variables importantes

- `MAIN_API_BASE_URL`: URL del sistema principal DMA (ej: `http://10.92.38.16:5000`).
- `DMA_MOBILE_API_KEY`: si usas API key en el sistema principal.
- `DMA_EXTERNO_SECRET`: clave de sesion Flask.
- `DMAEXTERNO_USERS`: usuarios permitidos en formato JSON.

## 3) Ejecutar

```bash
python app_externo.py
```

Por defecto arranca en `http://localhost:5055`.

## 4) Permisos por departamento

- Ing. Industrial -> `val_dep`
- Calidad -> `val_com`
- Compras / Planeacion -> `val_llega`, `val_recibo`
- IML -> `val_iml`, `val_skips`
