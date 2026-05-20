# Despliegue de DMAExterno en Vercel

## Estructura generada
- `vercel.json`: Configuración de builds y rutas para Vercel
- `api/index.py`: Entry point para Flask en Vercel (importa tu app)
- `requirements.txt`: (ya existe, Vercel lo detecta automáticamente)

## Pasos para subir a Vercel
1. Sube todo el contenido de `DMAExterno` a un nuevo repositorio (GitHub, GitLab, etc.)
2. En Vercel, crea un nuevo proyecto y conecta ese repositorio
3. Vercel detectará Python y usará `requirements.txt`
4. Pon tus variables de entorno en la sección "Environment Variables" de Vercel Dashboard (no subas `.env`)
5. ¡Listo! El endpoint será público en la URL que te dé Vercel

## Notas
- El archivo `.env` **NO** debe subirse, usa el panel de Vercel para variables sensibles.
- Si necesitas rutas estáticas, deberás adaptarlas o usar almacenamiento externo.
