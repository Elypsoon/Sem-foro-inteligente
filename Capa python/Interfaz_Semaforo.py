import tkinter as tk
import requests
from PIL import Image, ImageTk
import os

# ========== CONFIG ==========
esp32_ip_default = "192.168.100.178"
# Usamos el directorio actual para las imágenes
IMAGES_DIR = os.path.dirname(__file__)

# ========== VARIABLES GLOBALES ==========
current_image = None
blink_job = None
auto_refresh_job = None  # Para actualización periódica
routine_running = False  # Variable para controlar el estado de la rutina

# ========== HELPERS HTTP ==========
def url(path):
    return f"http://{ip_var.get().strip()}{path}"

def call_get(path, params=None):
    try:
        r = requests.get(url(path), params=params, timeout=2.5)
        r.raise_for_status()
        # intenta JSON, si no, regresa texto
        if "application/json" in r.headers.get("Content-Type", ""):
            return r.json()
        return {"text": r.text}
    except Exception as e:
        status_var.set(f"Error: {e}")
        return None

# ========== FUNCIONES PARA IMÁGENES ==========
def load_image(image_name):
    """Carga una imagen desde el directorio"""
    global current_image
    try:
        img_path = os.path.join(IMAGES_DIR, f"{image_name}.jpg")
        if os.path.exists(img_path):
            img = Image.open(img_path)
            img = img.resize((150, 300), Image.LANCZOS)  # Tamaño fijo para el semáforo
            photo = ImageTk.PhotoImage(img)
            image_label.configure(image=photo)
            current_image = photo  # Mantener referencia para evitar garbage collection
        else:
            status_var.set(f"Advertencia: Imagen no encontrada ({image_name}.jpg)")
    except Exception as e:
        status_var.set(f"Error cargando imagen: {e}")

def get_image_for_state(verde_on, amarillo_on, rojo_on):
    """Determina qué imagen cargar basado en el estado de las luces"""
    if verde_on and amarillo_on and rojo_on:
        return "todos"
    elif verde_on and amarillo_on:
        return "verde_amarillo"
    elif verde_on and rojo_on:
        return "verde_rojo"
    elif amarillo_on and rojo_on:
        return "amarillo_rojo"
    elif verde_on:
        return "verde"
    elif amarillo_on:
        return "amarillo"
    elif rojo_on:
        return "rojo"
    else:
        return "apagado"

def start_green_blink():
    """Inicia la secuencia de parpadeo para la luz verde"""
    global blink_job
    
    # Cancelar cualquier trabajo de parpadeo existente
    if blink_job:
        root.after_cancel(blink_job)
        blink_job = None
    
    blink_count = [0]
    max_blinks = 6  # 3 ciclos completos (on-off)
    
    def blink_green():
        global blink_job
        if blink_count[0] % 2 == 0:
            # Luz verde encendida
            load_image("verde")
        else:
            # Luz verde apagada durante parpadeo
            load_image("apagado")
        
        blink_count[0] += 1
        
        if blink_count[0] < max_blinks:
            # Continuar parpadeando, usando el mismo definido en el ESP32 (500ms)
            blink_job = root.after(500, blink_green)
        else:
            # Después de completar el parpadeo, refrescar estado
            blink_job = root.after(1000, refresh_status)
    
    # Iniciar secuencia de parpadeo
    blink_green()

# ========== ACTUALIZACIÓN AUTOMÁTICA ==========
def start_auto_refresh():
    """Inicia la actualización periódica cuando la rutina está en ejecución"""
    global auto_refresh_job
    
    # Cancelar cualquier trabajo de actualización existente
    if auto_refresh_job:
        root.after_cancel(auto_refresh_job)
    
    # Verificar el estado cada 1 segundo cuando la rutina está activa
    auto_refresh_job = root.after(1000, refresh_status)

def stop_auto_refresh():
    """Detiene la actualización periódica"""
    global auto_refresh_job
    if auto_refresh_job:
        root.after_cancel(auto_refresh_job)
        auto_refresh_job = None

# ========== CALLBACKS ==========
def refresh_status():
    global blink_job, auto_refresh_job, routine_running
    
    data_led = call_get("/led/status")
    data_rt = call_get("/routine/status")
    
    if data_led:
        verde_on = data_led.get('verde') == 'on'
        amarillo_on = data_led.get('amarillo') == 'on'
        rojo_on = data_led.get('rojo') == 'on'
        
        btn_green.configure(text=f"Verde: {'ON' if verde_on else 'OFF'}")
        btn_yellow.configure(text=f"Amarillo: {'ON' if amarillo_on else 'OFF'}")
        btn_red.configure(text=f"Rojo: {'ON' if rojo_on else 'OFF'}")
    
    if data_rt:
        running = data_rt.get("running")
        phase = data_rt.get("phase")
        status_var.set(f"Rutina: {'EN EJECUCIÓN' if running else 'DETENIDA'} | Fase: {phase}")
        
        # Actualizar estado del botón de rutina
        routine_running = running
        if running:
            btn_routine.configure(text="Detener rutina", bg="#F44336", fg="white")
            # Deshabilitar botones individuales cuando la rutina está activa
            btn_green.configure(state="disabled")
            btn_yellow.configure(state="disabled")
            btn_red.configure(state="disabled")
        else:
            btn_routine.configure(text="Iniciar rutina", bg="#4CAF50", fg="white")
            # Habilitar botones individuales cuando la rutina está inactiva
            btn_green.configure(state="normal")
            btn_yellow.configure(state="normal")
            btn_red.configure(state="normal")
        
        # Cancelar cualquier trabajo de parpadeo existente si no estamos en fase de parpadeo
        if blink_job and phase not in ["GREEN_BLINK_ON", "GREEN_BLINK_OFF"]:
            root.after_cancel(blink_job)
            blink_job = None
        
        # Actualizar imagen según estado actual
        if not running:
            # Detener la actualización automática si la rutina no está en ejecución
            stop_auto_refresh()
            # Mostrar estado según LEDs individuales si la rutina no está activa
            if data_led:
                image_name = get_image_for_state(verde_on, amarillo_on, rojo_on)
                load_image(image_name)
        else:
            # Programar la próxima actualización automática si la rutina está en ejecución
            start_auto_refresh()
            
            # Mostrar estado según la fase de la rutina
            if phase == "GREEN_STEADY":
                load_image("verde")
            elif phase in ["GREEN_BLINK_ON", "GREEN_BLINK_OFF"]:
                # Solo iniciar el efecto de parpadeo si no está ya en progreso
                if not blink_job:
                    start_green_blink()
            elif phase == "YELLOW":
                load_image("amarillo")
            elif phase == "RED":
                load_image("rojo")
            else:
                load_image("apagado")

def toggle_green():
    global routine_running
    if routine_running:
        status_var.set("No se puede modificar mientras la rutina está activa")
        return
    
    data = call_get("/led/verde/toggle")
    if data:
        btn_green.configure(text=f"Verde: {'ON' if data.get('state')=='on' else 'OFF'}")
        refresh_status()  # Actualizar imagen

def toggle_yellow():
    global routine_running
    if routine_running:
        status_var.set("No se puede modificar mientras la rutina está activa")
        return
    
    data = call_get("/led/amarillo/toggle")
    if data:
        btn_yellow.configure(text=f"Amarillo: {'ON' if data.get('state')=='on' else 'OFF'}")
        refresh_status()

def toggle_red():
    global routine_running
    if routine_running:
        status_var.set("No se puede modificar mientras la rutina está activa")
        return
    
    data = call_get("/led/rojo/toggle")
    if data:
        btn_red.configure(text=f"Rojo: {'ON' if data.get('state')=='on' else 'OFF'}")
        refresh_status()

def toggle_routine():
    """Alterna entre iniciar y detener la rutina según el estado actual"""
    global routine_running
    
    if routine_running:
        data = call_get("/routine/stop")
    else:
        data = call_get("/routine/start")
        
    if data:
        refresh_status()

def apply_timings():
    g_ms = int(float(scale_green.get())  * 1000)
    y_ms = int(float(scale_yellow.get()) * 1000)
    r_ms = int(float(scale_red.get())    * 1000)
    data = call_get("/timing", params={"green_ms": g_ms, "yellow_ms": y_ms, "red_ms": r_ms})
    if data:
        status_var.set("Tiempos actualizados.")
        refresh_status()

# Función para actualizar las etiquetas de valor de los sliders
def update_value_labels(event=None):
    green_value.configure(text=f"{scale_green.get():.1f} s")
    yellow_value.configure(text=f"{scale_yellow.get():.1f} s")
    red_value.configure(text=f"{scale_red.get():.1f} s")

# ========== UI ==========
root = tk.Tk()
root.title("Semáforo ESP32 - Control Remoto")
root.geometry("750x480")
root.configure(bg="#f0f0f0")

# Vars
ip_var = tk.StringVar(value=esp32_ip_default)
status_var = tk.StringVar(value="Listo.")

# Título principal
title_frame = tk.Frame(root, bg="#2196F3", padx=10, pady=8)
title_frame.pack(fill="x")
title_label = tk.Label(title_frame, text="Control de Semáforo ESP32", font=("Helvetica", 14, "bold"), 
                     fg="white", bg="#2196F3")
title_label.pack()

# Top bar
top = tk.Frame(root, padx=15, pady=10, bg="#f0f0f0")
top.pack(fill="x")

# Panel de conexión
conn_frame = tk.Frame(top, bg="#f0f0f0")
conn_frame.pack(fill="x")

tk.Label(conn_frame, text="Dirección IP:", bg="#f0f0f0").pack(side="left")
ip_entry = tk.Entry(conn_frame, textvariable=ip_var, width=18)
ip_entry.pack(side="left", padx=6)

refresh_btn = tk.Button(conn_frame, text="Refrescar estado", command=refresh_status, 
                     bg="#2196F3", fg="white", relief="flat", padx=10, pady=4)
refresh_btn.pack(side="left", padx=6)

status_label = tk.Label(conn_frame, textvariable=status_var, bg="#f0f0f0")
status_label.pack(side="right")

# Contenedor principal con tres paneles
main_container = tk.Frame(root, padx=15, pady=10, bg="#f0f0f0")
main_container.pack(fill="both", expand=True)

# Panel izquierdo: Control manual
left = tk.LabelFrame(main_container, text="Control manual", padx=10, pady=10, bg="#f0f0f0")
left.pack(side="left", fill="both", expand=True, padx=(0, 10))

# Botones de control con colores
btn_green = tk.Button(left, text="Verde: OFF", command=toggle_green, 
                    bg="#4CAF50", fg="white", relief="flat", padx=10, pady=8)
btn_green.pack(fill="x", pady=5)

btn_yellow = tk.Button(left, text="Amarillo: OFF", command=toggle_yellow, 
                     bg="#FFC107", fg="black", relief="flat", padx=10, pady=8)
btn_yellow.pack(fill="x", pady=5)

btn_red = tk.Button(left, text="Rojo: OFF", command=toggle_red, 
                  bg="#F44336", fg="white", relief="flat", padx=10, pady=8)
btn_red.pack(fill="x", pady=5)

tk.Frame(left, height=2, bg="#e0e0e0").pack(fill="x", pady=10)  # Separador

# Botón único para alternar rutina
btn_routine = tk.Button(left, text="Iniciar rutina", command=toggle_routine, 
                      bg="#4CAF50", fg="white", relief="flat", padx=10, pady=10)
btn_routine.pack(fill="x", pady=5)

# Panel central: imagen del semáforo
center = tk.LabelFrame(main_container, text="Estado actual", padx=10, pady=10, bg="#f0f0f0")
center.pack(side="left", fill="both", expand=True, padx=10)

# Marco para la imagen con borde
image_frame = tk.Frame(center, borderwidth=2, relief="groove", bg="white")
image_frame.pack(fill="both", expand=True, padx=10, pady=10)

# Etiqueta para la imagen
image_label = tk.Label(image_frame, bg="white")
image_label.pack(fill="both", expand=True, padx=5, pady=5)

# Panel derecho: ajustes de tiempo
right = tk.LabelFrame(main_container, text="Tiempos de rutina (segundos)", padx=10, pady=10, bg="#f0f0f0")
right.pack(side="right", fill="both", expand=True, padx=(10, 0))

# Controles de tiempo con etiquetas de valor
green_frame = tk.Frame(right, bg="#f0f0f0")
green_frame.pack(fill="x", pady=5)
tk.Label(green_frame, text="Verde (antes de parpadeo):", bg="#f0f0f0").pack(anchor="w")
scale_green = tk.Scale(green_frame, from_=1.0, to=30.0, resolution=0.5, orient="horizontal",
                     bg="#f0f0f0", highlightthickness=0)
scale_green.set(5.0)
scale_green.pack(side="left", fill="x", expand=True)
green_value = tk.Label(green_frame, text="5.0 s", width=6, bg="#f0f0f0")
green_value.pack(side="right", padx=(5, 0))

yellow_frame = tk.Frame(right, bg="#f0f0f0")
yellow_frame.pack(fill="x", pady=5)
tk.Label(yellow_frame, text="Amarillo:", bg="#f0f0f0").pack(anchor="w")
scale_yellow = tk.Scale(yellow_frame, from_=0.5, to=10.0, resolution=0.5, orient="horizontal",
                      bg="#f0f0f0", highlightthickness=0)
scale_yellow.set(1.5)
scale_yellow.pack(side="left", fill="x", expand=True)
yellow_value = tk.Label(yellow_frame, text="1.5 s", width=6, bg="#f0f0f0")
yellow_value.pack(side="right", padx=(5, 0))

red_frame = tk.Frame(right, bg="#f0f0f0")
red_frame.pack(fill="x", pady=5)
tk.Label(red_frame, text="Rojo:", bg="#f0f0f0").pack(anchor="w")
scale_red = tk.Scale(red_frame, from_=2.0, to=60.0, resolution=0.5, orient="horizontal",
                   bg="#f0f0f0", highlightthickness=0)
scale_red.set(9.5)
scale_red.pack(side="left", fill="x", expand=True)
red_value = tk.Label(red_frame, text="9.5 s", width=6, bg="#f0f0f0")
red_value.pack(side="right", padx=(5, 0))

# Vincular eventos para actualizar etiquetas de valor
scale_green.bind("<Motion>", update_value_labels)
scale_yellow.bind("<Motion>", update_value_labels)
scale_red.bind("<Motion>", update_value_labels)

# Botón de aplicar con estilo destacado
apply_btn = tk.Button(right, text="Aplicar tiempos", command=apply_timings, 
                    bg="#673AB7", fg="white", relief="flat", padx=10, pady=8)
apply_btn.pack(fill="x", pady=10)

# Barra de estado inferior
footer = tk.Frame(root, bg="#e0e0e0", padx=10, pady=5)
footer.pack(fill="x", side="bottom")
tk.Label(footer, text="© 2025 Control de Semáforo ESP32", font=("Helvetica", 8), 
       bg="#e0e0e0").pack(side="left")
tk.Label(footer, text="v1.0", font=("Helvetica", 8), bg="#e0e0e0").pack(side="right")

# Función para limpiar recursos al cerrar
def on_closing():
    global blink_job, auto_refresh_job
    if blink_job:
        root.after_cancel(blink_job)
    if auto_refresh_job:
        root.after_cancel(auto_refresh_job)
    root.destroy()

root.protocol("WM_DELETE_WINDOW", on_closing)

# Cargar imagen inicial
load_image("apagado")  # Imagen por defecto

# Initial sync
refresh_status()

root.mainloop()