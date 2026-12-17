# Laboratorio Dental: control de órdenes de trabajo (Django)

Aplicación web para que un laboratorio dental registre y dé seguimiento a las órdenes de trabajo que le mandan las clínicas: qué se pidió, para cuándo se prometió, en qué etapa va, quién la trabaja y si va atrasada.

> **Todos los datos son sintéticos.** Las clínicas ("Clínica Demo Norte"…), los técnicos ("Técnico Demo A"…) y los casos ("CASO-0001") son ficticios y los genera un script. No hay datos de pacientes, clínicas ni laboratorios reales. Los casos se identifican con un código, nunca con el nombre del paciente.

## El problema

En un laboratorio dental pequeño, las órdenes llegan por WhatsApp, papel o fotos, y el seguimiento se lleva en una libreta o un Excel. Las preguntas de todos los días son: *¿qué órdenes están atrasadas?*, *¿qué se entrega mañana?*, *¿en qué etapa va la corona de tal clínica?*, *¿cuántos trabajos tiene cada técnico?*. Cuando nadie lo sabe con certeza, se entregan trabajos tarde y se pierde el historial de retrabajos. Esta app pone las órdenes en un solo lugar, con reglas claras de avance y un historial de cada cambio.

## Qué hace

- **Inicio de sesión.** Sin cuenta no se ve nada. Hay tres usuarios de demostración con permisos distintos (ver abajo).
- **Tablero:** órdenes abiertas, atrasadas, las que vencen en 2 días, entregadas del mes y cuántas de ellas salieron a tiempo, monto entregado del mes, conteo por estatus y carga por técnico.
- **Lista de órdenes** con búsqueda (folio, caso o clínica) y filtros por estatus, clínica, técnico y "solo atrasadas". Paginada.
- **Detalle de la orden:** todos los datos, el formulario para cambiar el estatus y el historial de cambios (quién, cuándo, de qué estatus a cuál, nota).
- **Alta y edición** de órdenes con formulario. El folio (`DL-2026-0001`) se genera solo.
- **Exportar CSV** de la lista filtrada, que abre en Excel.
- **Panel de administración de Django** (`/admin/`) para clínicas, técnicos y órdenes, con filtro propio de "atrasadas".
- **API REST** con Django REST Framework (`/api/`), navegable desde el navegador.

### Flujo de estatus

```mermaid
stateDiagram-v2
    [*] --> Recibida
    Recibida --> EnProceso: en_proceso
    Recibida --> Cancelada
    EnProceso --> EnPrueba: prueba
    EnPrueba --> EnProceso
    EnProceso --> Terminada
    EnPrueba --> Terminada
    EnProceso --> Cancelada
    Terminada --> Entregada
    Terminada --> Retrabajo
    Entregada --> Retrabajo
    Retrabajo --> EnProceso
    Retrabajo --> Cancelada
```

La app no deja saltarse pasos: por ejemplo, una orden "Recibida" no puede pasar directo a "Entregada". La regla está en un solo lugar (`WorkOrder.change_status`) y la usan tanto la pantalla como la API. Cada cambio queda en el historial.

### Permisos

| Usuario | Contraseña (solo demo) | Puede |
|---|---|---|
| `recepcion` | `demo-recepcion-2026` | Ver todo, crear y editar órdenes, cambiar estatus |
| `tecnico` | `demo-tecnico-2026` | Ver todo y cambiar estatus; no puede crear ni editar órdenes |
| `admin` | `demo-admin-2026` | Todo lo anterior y el panel `/admin/` |

## Capturas

| Tablero | Detalle de una orden |
|---|---|
| ![Tablero](docs/tablero.png) | ![Detalle](docs/detalle.png) |

| Lista de órdenes | API REST |
|---|---|
| ![Lista](docs/ordenes.png) | ![API](docs/api.png) |

## Qué piezas de Django muestra

| Pieza | Dónde |
|---|---|
| **Modelos y ORM** | `orders/models.py`: `Clinic`, `Technician`, `WorkOrder`, `StatusChange`, con llaves foráneas, `CheckConstraint` (la entrega no puede ser antes de la recepción) e índice por estatus y fecha |
| **QuerySet propio** | `WorkOrderQuerySet`: `.open()`, `.overdue()`, `.due_soon()`, `.search()` |
| **Migraciones** | `orders/migrations/0001_initial.py` |
| **Admin** | `orders/admin.py`: filtros, búsqueda, historial en línea, filtro personalizado |
| **Formularios** | `orders/forms.py`: `ModelForm` para alta/edición, formularios de cambio de estatus y de filtros, con validación de fechas |
| **Autenticación y permisos** | Login/logout de Django, `LoginRequiredMixin`, grupos `recepcion` y `tecnicos` |
| **Vistas y plantillas** | Vistas basadas en clases (`ListView`, `DetailView`, `CreateView`, `UpdateView`), plantillas con herencia (`base.html`) |
| **API REST (DRF)** | `orders/api.py` y `orders/serializers.py`: viewsets, paginación, filtros, acción `status`, endpoint `summary` |
| **Comando propio** | `manage.py seed_demo`: genera los datos sintéticos |
| **Pruebas** | `tests/`: 37 pruebas con pytest-django |

## Cómo correrlo

Necesitas Python 3.10 o superior. Por defecto usa **SQLite**, que viene con Python y no requiere instalar nada.

```bash
cd dental-lab-work-orders
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate          # crea las tablas
python manage.py seed_demo        # carga 120 órdenes sintéticas y los usuarios demo
python -m pytest -q               # 37 pruebas
python manage.py runserver        # abre http://127.0.0.1:8000
```

Con `make`: `make setup`, `make demo` (migrate + seed), `make test`, `make run`.

Páginas: `/` tablero · `/ordenes/` lista · `/ordenes/nueva/` alta · `/admin/` administración · `/api/` API.

### API REST

La API pide iniciar sesión (la sesión del navegador sirve) o usuario y contraseña con Basic Auth.

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/api/orders/` | Lista paginada. Filtros: `?status=`, `?clinic=`, `?technician=`, `?overdue=true`, `?q=`, `?ordering=due_date` |
| POST | `/api/orders/` | Crea una orden (nace en "recibida") |
| GET / PUT / PATCH | `/api/orders/{id}/` | Consulta o edita datos. El estatus **no** se cambia aquí |
| POST | `/api/orders/{id}/status/` | Cambia el estatus: `{"status": "en_proceso", "note": "..."}`. Devuelve 400 si el paso no está permitido |
| GET | `/api/clinics/`, `/api/technicians/` | Catálogos (solo lectura) |
| GET | `/api/summary/` | Los conteos del tablero en JSON |

No hay DELETE: una orden se cancela, no se borra, para conservar el historial.

```bash
curl -u recepcion:demo-recepcion-2026 http://127.0.0.1:8000/api/summary/
curl -u recepcion:demo-recepcion-2026 -X POST http://127.0.0.1:8000/api/orders/3/status/ \
  -H "Content-Type: application/json" -d '{"status": "en_proceso"}'
```

### PostgreSQL (opcional)

Si defines `POSTGRES_DB`, la app usa PostgreSQL en lugar de SQLite:

```bash
export POSTGRES_DB=labdb POSTGRES_USER=labdemo POSTGRES_PASSWORD=labdemo POSTGRES_HOST=localhost
python manage.py migrate && python manage.py seed_demo
python -m pytest -q
```

**Verificado:** las 37 pruebas pasan en SQLite y en PostgreSQL 17 local, y las migraciones y `seed_demo` corren en ambos.

### Docker

Hay un `Dockerfile` (migra, carga datos demo y corre las pruebas al construir). **No se construyó la imagen** porque Docker no estaba instalado en la máquina donde se preparó el proyecto.

## Pruebas

`python -m pytest -q` → **37 passed** (SQLite y PostgreSQL). Cubren: generación de folios, restricciones de fechas, transiciones válidas e inválidas, historial, cálculo de atrasadas, login obligatorio, permisos por grupo, formularios, exportación CSV, páginas del admin, autenticación y reglas de la API, y que los datos sintéticos sean reproducibles y su historial sea coherente.

## Limitaciones

- Es un proyecto de portafolio, no un sistema en producción. No tiene despliegue, envío de correos ni notificaciones.
- Los datos son sintéticos y más ordenados que los reales.
- Los permisos son simples (dos grupos). No hay portal para que las clínicas consulten sus órdenes.
- La API usa sesión o Basic Auth; no tiene tokens (JWT) ni límite de peticiones.
- El folio se genera buscando el último del año. Para muchas altas simultáneas convendría una secuencia de la base de datos.

## Siguientes pasos

1. Probarlo con órdenes reales del laboratorio y medir cuántas se entregan tarde antes y después.
2. Aviso por correo o WhatsApp cuando una orden está por vencer.
3. Portal de consulta para clínicas, con acceso solo a sus propias órdenes.
4. Tokens para la API y despliegue con PostgreSQL.

## Para entrevista (párrafo corto)

> "Hice un control de órdenes de trabajo para laboratorio dental con Django. Tiene modelos para clínicas, técnicos, órdenes e historial de estatus, panel de administración, formularios con validación, inicio de sesión con dos roles, y una API REST con Django REST Framework. La regla principal es que una orden solo puede avanzar por pasos válidos, por ejemplo no puede pasar de recibida a entregada, y esa regla está en un solo método que usan tanto la pantalla como la API. Tiene 37 pruebas que pasan en SQLite y en PostgreSQL. Todos los datos son sintéticos y todavía no está en producción."
