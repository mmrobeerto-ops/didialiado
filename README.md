# DiDi Aliado Tijuana · Aliado Zona Este

Proyecto de **Aliado Zona Este** (Jesús Gaxiola), Aliado Autorizado de DiDi en Tijuana, Tecate y Rosarito.

| Carpeta | Qué es |
|---|---|
| `docs/` | Página web pública: **https://didialiadotijuana.com**. Archivo único `index.html`, publicado con GitHub Pages. |
| `agente/` | Agente de IA para WhatsApp (663 148 5878): Python con FastAPI y Claude. Instrucciones en `agente/README.md`. |
| `agente/lector-reporte-didi.js` | Lector del Excel semanal de DiDi que usa el panel de la página. |

## Publicar la página en didialiadotijuana.com

1. En GitHub: **Settings → Pages → Build and deployment → Source: Deploy from a branch**. Elige la rama `main` y la carpeta `/docs`, y guarda.
2. En **Custom domain** debe aparecer `didialiadotijuana.com`; lo toma del archivo `docs/CNAME`.
3. En el proveedor donde compraste el dominio, entra al **DNS** y agrega:
   - Cuatro registros **A** para `@`: `185.199.108.153`, `185.199.109.153`, `185.199.110.153` y `185.199.111.153`.
   - Un registro **CNAME** para `www` que apunte a `mmrobeerto-ops.github.io`.
4. Cuando GitHub verifique el dominio (puede tardar de minutos a unas horas), activa **Enforce HTTPS**.

## Panel de prueba

La página pública no muestra el botón del panel. Para la demostración, abre **https://didialiadotijuana.com/?demo=1**; el PIN de prueba es `2026`. Es un prototipo: los datos viven en el navegador y se pierden al cerrar. La versión real del panel se conectará al servidor del agente.

## Reglas del repositorio

- **Nunca subir el Excel de DiDi** ni archivos con CURP, teléfonos o datos de conductores. El `.gitignore` bloquea `.xlsx`, `.csv` y `.env`.
- Las claves (Meta, Claude, `ADMIN_KEY`) van solo en las variables de entorno del servidor, nunca en el código.
- El repositorio es **público**: todo lo que se suba aquí lo puede ver cualquiera.
