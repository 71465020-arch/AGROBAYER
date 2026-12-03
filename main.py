from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import mysql.connector
from pydantic import BaseModel
from typing import Optional

app = FastAPI(title="Agrobayer SGCT API")

# 🔓 Permitir que Flutter consuma esta API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# 📦 MODELOS DE DATOS (Pydantic)
# ==========================================
class LoteCreate(BaseModel):
    codigo_lote: str
    variedad: str
    fecha_cosecha: str
    parcela: str
    clima_cosecha: str
    humedad: float
    pureza: float
    germinacion: float
    plagas: str
    peso_neto: float
    tipo_envase: str
    tratamiento: str
    ubicacion_bodega: str
    temperatura_almacen: float
    humedad_almacen: float
    ultimo_muestreo: str
    registrado_por: str
    cantidad_sacos: int
    saco_inicial: int
    kg_materia_prima: Optional[float] = 0.0
    kg_semilla_final: Optional[float] = 0.0
    costo_produccion: Optional[float] = 0.0
    precio_venta: Optional[float] = 0.0

class DeleteRequest(BaseModel):
    rol_usuario: str

class LoginRequest(BaseModel):
    usuario: str
    password: str

class ActualizarLegalRequest(BaseModel):
    estado: str
    fecha_vencimiento: Optional[str] = None

class HistorialCreate(BaseModel):
    etapa: str
    fecha: str
    responsable: str
    observaciones: Optional[str] = ""

class CompradorCreate(BaseModel):
    tipo_persona: str
    razon_social: str
    documento_identidad: str
    pais: str
    direccion: str
    contacto_nombre: str
    correo: str
    telefono: str

class EnvioCreate(BaseModel):
    comprador_id: int
    destino_id: int
    puerto_origen: str
    fecha_salida: Optional[str] = None

class SeguimientoCreate(BaseModel):
    ubicacion_actual: str
    estado_etapa: str
    observaciones: str = ""

class VentaCompletaRequest(BaseModel):
    codigo_lote_base: str
    comprador_id: int
    envio_id: int
    cantidad_sacos: int
    precio_unitario: float
    estado_pago: str = "Pendiente"


# ==========================================
# ⚙️ CONEXIÓN A BASE DE DATOS
# ==========================================
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="", 
        database="agrobayer_sgct"
    )

@app.get("/")
def read_root():
    return {"mensaje": "API de Trazabilidad Agrobayer funcionando correctamente 🚀"}

# ==========================================
# 🔐 LOGIN
# ==========================================
@app.post("/api/login")
def login(datos: LoginRequest):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        query = "SELECT id, nombre_completo, usuario, rol FROM usuarios WHERE usuario = %s AND password = %s"
        cursor.execute(query, (datos.usuario, datos.password))
        user = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if user is None:
            raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")
        return user
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error en la base de datos: {err}")

# ==========================================
# 📦 CRUD DE LOTES
# ==========================================
@app.get("/api/lotes")
def obtener_todos_los_lotes():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        query = "SELECT * FROM lotes ORDER BY fecha_registro DESC"
        cursor.execute(query)
        lotes = cursor.fetchall()
        cursor.close()
        conn.close()
        
        for lote in lotes:
            for key, value in lote.items():
                if hasattr(value, 'isoformat'):
                    lote[key] = value.isoformat()
        return lotes
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error en la base de datos: {err}")

@app.get("/api/lotes/{codigo_lote}")
def obtener_lote(codigo_lote: str):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Hacemos JOIN para traer el nombre del comprador y el código de envío
        query = """
            SELECT l.*, 
                   c.razon_social as nombre_comprador, 
                   e.codigo_envio as codigo_envio
            FROM lotes l
            LEFT JOIN compradores c ON l.comprador_id = c.id
            LEFT JOIN envios e ON l.envio_id = e.id
            WHERE l.codigo_lote = %s
        """
        cursor.execute(query, (codigo_lote,))
        lote = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if lote is None:
            raise HTTPException(status_code=404, detail="Lote no encontrado en el sistema")
            
        # Convertir fechas a texto
        for key, value in lote.items():
            if hasattr(value, 'isoformat'):
                lote[key] = value.isoformat()
        return lote
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error en la base de datos: {err}")
# Mejorar el Backend para traer nombres en lugar de IDs
@app.post("/api/lotes")
def crear_lote(lote: LoteCreate):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Verificar si el código base ya existe
        cursor.execute("SELECT id FROM lotes WHERE codigo_lote LIKE %s", (f"{lote.codigo_lote}-%",))
        resultados = cursor.fetchall()  # 👈 Usamos fetchall() para consumir todos los resultados
        if resultados:
            cursor.close()
            conn.close()
            raise HTTPException(status_code=400, detail="El código de lote ya existe. Use uno diferente.")

        # Bucle para registrar cada saco
        for i in range(lote.cantidad_sacos):
            numero_saco_actual = lote.saco_inicial + i
            codigo_qr_unico = f"{lote.codigo_lote}-S{numero_saco_actual:02d}" 
            
            query = """
                INSERT INTO lotes (
                    codigo_lote, variedad, fecha_cosecha, parcela, clima_cosecha,
                    humedad, pureza, germinacion, plagas,
                    saco_numero, peso_neto, tipo_envase, tratamiento,
                    ubicacion_bodega, temperatura_almacen, humedad_almacen, ultimo_muestreo,
                    registrado_por, kg_materia_prima, kg_semilla_final, costo_produccion, precio_venta
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            values = (
                codigo_qr_unico, lote.variedad, lote.fecha_cosecha, lote.parcela, lote.clima_cosecha,
                lote.humedad, lote.pureza, lote.germinacion, lote.plagas,
                f"Saco {numero_saco_actual}", lote.peso_neto, lote.tipo_envase, lote.tratamiento,
                lote.ubicacion_bodega, lote.temperatura_almacen, lote.humedad_almacen, lote.ultimo_muestreo,
                lote.registrado_por, lote.kg_materia_prima, lote.kg_semilla_final, lote.costo_produccion, lote.precio_venta
            )
            cursor.execute(query, values)
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return {"mensaje": f"Se registraron {lote.cantidad_sacos} sacos para el lote {lote.codigo_lote}"}
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error en la base de datos: {err}")

@app.delete("/api/lotes/{codigo_lote}")
def eliminar_lote(codigo_lote: str, datos: DeleteRequest):
    if datos.rol_usuario != 'admin':
        raise HTTPException(status_code=403, detail="Acceso denegado.")
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM lotes WHERE codigo_lote = %s", (codigo_lote,))
        if not cursor.fetchone():
            cursor.close()
            conn.close()
            raise HTTPException(status_code=404, detail="Lote no encontrado")
            
        cursor.execute("DELETE FROM lotes WHERE codigo_lote = %s", (codigo_lote,))
        conn.commit()
        cursor.close()
        conn.close()
        return {"mensaje": f"Lote {codigo_lote} eliminado correctamente"}
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error en la base de datos: {err}")

# ==========================================
# ⚖️ MÓDULO LEGAL
# ==========================================
@app.get("/api/legales")
def obtener_documentos():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM documentos_legales")
        docs = cursor.fetchall()
        cursor.close()
        conn.close()
        return docs
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

@app.put("/api/legales/{id}")
def actualizar_documento(id: int, datos: ActualizarLegalRequest):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        query = "UPDATE documentos_legales SET estado = %s, fecha_vencimiento = %s WHERE id = %s"
        cursor.execute(query, (datos.estado, datos.fecha_vencimiento, id))
        conn.commit()
        cursor.close()
        conn.close()
        return {"mensaje": "Documento legal actualizado correctamente"}
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

# ==========================================
# 🕒 HISTORIAL
# ==========================================
@app.get("/api/lotes/{codigo_lote}/historial")
def obtener_historial(codigo_lote: str):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM historial_lotes WHERE codigo_lote LIKE %s ORDER BY id ASC", (f"%{codigo_lote}%",))
        historial = cursor.fetchall()
        cursor.close()
        conn.close()
        return historial
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

@app.post("/api/lotes/{codigo_lote}/historial")
def agregar_historial(codigo_lote: str, datos: HistorialCreate):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        query = "INSERT INTO historial_lotes (codigo_lote, etapa, fecha, responsable, observaciones) VALUES (%s, %s, %s, %s, %s)"
        cursor.execute(query, (codigo_lote, datos.etapa, datos.fecha, datos.responsable, datos.observaciones))
        conn.commit()
        cursor.close()
        conn.close()
        return {"mensaje": "Etapa de seguimiento agregada"}
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

# ==========================================
# 📊 DASHBOARD
# ==========================================
@app.get("/api/dashboard")
def obtener_metricas():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM lotes")
        lotes = cursor.fetchall()
        cursor.close()
        conn.close()
        
        total_lotes = len(lotes)
        total_merma_kg = 0
        ganancia_total = 0
        lotes_aprobados = 0
        
        for l in lotes:
            entrada = l.get('kg_materia_prima') or 0
            salida = l.get('kg_semilla_final') or 0
            if entrada > 0:
                total_merma_kg += (entrada - salida)
            
            costo = l.get('costo_produccion') or 0
            venta = l.get('precio_venta') or 0
            ganancia_total += (venta - costo)
            
            humedad = l.get('humedad') or 100
            pureza = l.get('pureza') or 0
            if humedad < 9.0 and pureza > 95.0:
                lotes_aprobados += 1

        return {
            "total_lotes": total_lotes,
            "total_merma_kg": round(total_merma_kg, 2),
            "ganancia_total": round(ganancia_total, 2),
            "lotes_aprobados": lotes_aprobados
        }
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

# ==========================================
# 🌍 VENTAS, COMPRADORES, ENVÍOS Y DESTINOS
# ==========================================

@app.post("/api/compradores")
def crear_comprador(comprador: CompradorCreate):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        query = """
            INSERT INTO compradores (tipo_persona, razon_social, documento_identidad, pais, direccion, contacto_nombre, correo, telefono) 
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(query, (
            comprador.tipo_persona, comprador.razon_social, comprador.documento_identidad, 
            comprador.pais, comprador.direccion, comprador.contacto_nombre, comprador.correo, comprador.telefono
        ))
        conn.commit()
        cursor.close()
        conn.close()
        return {"mensaje": "Comprador registrado exitosamente"}
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error en la base de datos: {err}")

@app.get("/api/compradores")
def listar_compradores():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM compradores")
        compradores = cursor.fetchall()
        cursor.close()
        conn.close()
        return compradores
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

@app.get("/api/destinos")
def listar_destinos():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM destinos")
        destinos = cursor.fetchall()
        cursor.close()
        conn.close()
        return destinos
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

@app.post("/api/envios")
def crear_envio(envio: EnvioCreate):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # 1. Generar código automático
        cursor.execute("SELECT COUNT(*) as total FROM envios")
        total = cursor.fetchone()['total']
        nuevo_numero = total + 1
        codigo_automatico = f"ENV-2026-{nuevo_numero:04d}"
        
        # 2. Insertar
        query = """
            INSERT INTO envios (codigo_envio, comprador_id, destino_id, puerto_origen, fecha_salida, estado) 
            VALUES (%s, %s, %s, %s, %s, 'En preparación')
        """
        cursor.execute(query, (codigo_automatico, envio.comprador_id, envio.destino_id, envio.puerto_origen, envio.fecha_salida))
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return {"mensaje": "Envío registrado exitosamente", "codigo": codigo_automatico}
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

@app.get("/api/envios")
def listar_envios():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT e.id, e.codigo_envio, e.comprador_id, e.destino_id, e.puerto_origen, e.estado,
                   COALESCE(c.razon_social, 'Sin Comprador') AS nombre_comprador,
                   COALESCE(d.nombre_lugar, 'Sin Destino') AS nombre_destino
            FROM envios e 
            LEFT JOIN compradores c ON e.comprador_id = c.id
            LEFT JOIN destinos d ON e.destino_id = d.id
        """
        cursor.execute(query)
        envios = cursor.fetchall()
        cursor.close()
        conn.close()
        return envios
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

@app.post("/api/envios/{envio_id}/seguimiento")
def agregar_seguimiento(envio_id: int, datos: SeguimientoCreate):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        query = "INSERT INTO seguimiento_envio (envio_id, ubicacion_actual, estado_etapa, observaciones) VALUES (%s, %s, %s, %s)"
        cursor.execute(query, (envio_id, datos.ubicacion_actual, datos.estado_etapa, datos.observaciones))
        conn.commit()
        cursor.close()
        conn.close()
        return {"mensaje": "Seguimiento registrado"}
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

@app.get("/api/envios/{envio_id}/seguimiento")
def obtener_seguimiento(envio_id: int):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM seguimiento_envio WHERE envio_id = %s ORDER BY fecha_hora DESC", (envio_id,))
        historial = cursor.fetchall()
        cursor.close()
        conn.close()
        return historial
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")

@app.post("/api/ventas")
def registrar_venta(venta: VentaCompletaRequest):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        query_sacos = "SELECT codigo_lote FROM lotes WHERE codigo_lote LIKE %s AND estado_lote = 'Disponible' LIMIT %s"
        cursor.execute(query_sacos, (f"{venta.codigo_lote_base}-S%", venta.cantidad_sacos))
        sacos = cursor.fetchall()
        
        if len(sacos) < venta.cantidad_sacos:
            raise HTTPException(status_code=400, detail="No hay suficientes sacos disponibles en este lote")

        total_venta = venta.cantidad_sacos * venta.precio_unitario
        codigo_venta = f"VT-{venta.codigo_lote_base}-{venta.comprador_id}"
        
        query_venta = """
            INSERT INTO ventas (codigo_venta, comprador_id, envio_id, cantidad_sacos, precio_unitario, total_venta, estado_pago)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(query_venta, (codigo_venta, venta.comprador_id, venta.envio_id, venta.cantidad_sacos, venta.precio_unitario, total_venta, venta.estado_pago))
        venta_id = cursor.lastrowid

        for saco in sacos:
            query_update = "UPDATE lotes SET estado_lote = 'Vendido', fecha_venta = NOW(), comprador_id = %s, envio_id = %s, venta_id = %s WHERE codigo_lote = %s"
            cursor.execute(query_update, (venta.comprador_id, venta.envio_id, venta_id, saco['codigo_lote']))
        
        conn.commit()
        cursor.close()
        conn.close()
        return {"mensaje": f"Venta registrada. Se vendieron {venta.cantidad_sacos} sacos por un total de S/ {total_venta}"}
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error en la base de datos: {err}")

@app.get("/api/lotes-disponibles")
def obtener_lotes_disponibles():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT DISTINCT codigo_lote FROM lotes WHERE estado_lote != 'Vendido' OR estado_lote IS NULL")
        lotes = cursor.fetchall()
        cursor.close()
        conn.close()
        
        lotes_base = set()
        for l in lotes:
            codigo = l['codigo_lote']
            base = codigo.split('-S')[0]
            lotes_base.add(base)
            
        return list(lotes_base)
    except mysql.connector.Error as err:
        raise HTTPException(status_code=500, detail=f"Error: {err}")