#include <WiFi.h>
#include <WebServer.h>

// ========= CONFIG WIFI =========
const char* ssid     = "Totalplay-ECA5";
const char* password = "ECA52620ux3fhbRX";

// ========= PINES =========
#define PIN_LED_VERDE     21
#define PIN_LED_AMARILLO  22
#define PIN_LED_ROJO      23

// Cambiar si el comportamiento de los LEDs está invertido
const bool ACTIVE_LOW = false;

// ========= ENUM Y PROTOTIPOS =========
// Estas fases se usan para controlar el comportamiento del semáforo
enum Phase : uint8_t { IDLE, GREEN_STEADY, GREEN_BLINK_ON, GREEN_BLINK_OFF, YELLOW_PHASE, RED_PHASE };

void setPhase(Phase p);
const char* phaseToText(Phase p);

// ========= HELPERS I/O =========
inline void ledOn(uint8_t pin)  { digitalWrite(pin, ACTIVE_LOW ? LOW  : HIGH); }
inline void ledOff(uint8_t pin) { digitalWrite(pin, ACTIVE_LOW ? HIGH : LOW ); }
inline bool isLedOn(uint8_t pin){
  int v = digitalRead(pin);
  return ACTIVE_LOW ? (v == LOW) : (v == HIGH);
}
void apagarTodos(){ ledOff(PIN_LED_VERDE); ledOff(PIN_LED_AMARILLO); ledOff(PIN_LED_ROJO); }

// ========= SERVIDOR =========
WebServer server(80);

// ========= TIEMPOS (ms) =========
// Estos son los valores por defecto
uint32_t GREEN_MS  = 5000;  // Verde fijo antes del parpadeo
uint32_t YELLOW_MS = 1500;  // Amarillo fijo
uint32_t RED_MS    = 9500;  // Rojo fijo

const uint16_t BLINK_INTERVAL_MS = 500;
const uint8_t  BLINK_CYCLES      = 3;

// ========= RUTINA NO BLOQUEANTE =========
bool routineRunning = false;
Phase phase = IDLE;
unsigned long phaseStart = 0;
uint8_t blinkDone = 0;

void setPhase(Phase p){
  phase = p;
  phaseStart = millis();
}

const char* phaseToText(Phase p){
  switch(p){
    case IDLE:            return "IDLE";
    case GREEN_STEADY:    return "GREEN_STEADY";
    case GREEN_BLINK_ON:  return "GREEN_BLINK_ON";
    case GREEN_BLINK_OFF: return "GREEN_BLINK_OFF";
    case YELLOW_PHASE:    return "YELLOW";
    case RED_PHASE:       return "RED";
    default:              return "UNKNOWN";
  }
}

// ========= RESPUESTAS JSON =========
void sendJSON(const String& s){
  server.send(200, "application/json", s);
}
String ledStateJSON(){
  String j = "{";
  j += "\"verde\":\"";    j += (isLedOn(PIN_LED_VERDE)    ? "on" : "off"); j += "\",";
  j += "\"amarillo\":\""; j += (isLedOn(PIN_LED_AMARILLO) ? "on" : "off"); j += "\",";
  j += "\"rojo\":\"";     j += (isLedOn(PIN_LED_ROJO)     ? "on" : "off"); j += "\"";
  j += "}";
  return j;
}
String routineStatusJSON(){
  String j = "{";
  j += "\"running\":"; j += (routineRunning ? "true" : "false"); j += ",";
  j += "\"phase\":\""; j += phaseToText(phase); j += "\",";
  j += "\"timings_ms\":{";
  j += "\"green\":";  j += String(GREEN_MS);  j += ",";
  j += "\"yellow\":"; j += String(YELLOW_MS); j += ",";
  j += "\"red\":";    j += String(RED_MS);
  j += "}}";
  return j;
}

// ========= HANDLERS LED =========
void handleOn(uint8_t pin, const char* color){
  ledOn(pin);
  String j = String("{\"color\":\"") + color + "\",\"state\":\"on\"}";
  sendJSON(j);
}
void handleOff(uint8_t pin, const char* color){
  ledOff(pin);
  String j = String("{\"color\":\"") + color + "\",\"state\":\"off\"}";
  sendJSON(j);
}
void handleToggle(uint8_t pin, const char* color){
  bool nowOn = !isLedOn(pin);
  if(nowOn) ledOn(pin); else ledOff(pin);
  String j = String("{\"color\":\"") + color + "\",\"state\":\"" + (nowOn ? "on" : "off") + "\"}";
  sendJSON(j);
}

// ========= CLAMP UTIL PARA MS =========
static inline uint32_t clampMs(long v, uint32_t minv = 100){
  if (v < (long)minv) v = (long)minv;
  return (uint32_t)v;
}

// ========= SETUP =========
void setup(){
  Serial.begin(115200);

  pinMode(PIN_LED_VERDE, OUTPUT);
  pinMode(PIN_LED_AMARILLO, OUTPUT);
  pinMode(PIN_LED_ROJO, OUTPUT);

  // Asegura todo apagado al inicio
  apagarTodos();

  // Conexión WiFi
  WiFi.begin(ssid, password);
  Serial.print("Conectando a WiFi");
  while (WiFi.status() != WL_CONNECTED){
    delay(500);
    Serial.print(".");
  }
  Serial.println("\n¡Conectado!");
  Serial.print("IP: ");
  Serial.println(WiFi.localIP());

  // ===== RUTAS LEDS =====
  server.on("/led/verde/on",       HTTP_GET, [](){ handleOn(PIN_LED_VERDE, "verde"); });
  server.on("/led/verde/off",      HTTP_GET, [](){ handleOff(PIN_LED_VERDE, "verde"); });
  server.on("/led/verde/toggle",   HTTP_GET, [](){ handleToggle(PIN_LED_VERDE, "verde"); });

  server.on("/led/amarillo/on",    HTTP_GET, [](){ handleOn(PIN_LED_AMARILLO, "amarillo"); });
  server.on("/led/amarillo/off",   HTTP_GET, [](){ handleOff(PIN_LED_AMARILLO, "amarillo"); });
  server.on("/led/amarillo/toggle",HTTP_GET, [](){ handleToggle(PIN_LED_AMARILLO, "amarillo"); });

  server.on("/led/rojo/on",        HTTP_GET, [](){ handleOn(PIN_LED_ROJO, "rojo"); });
  server.on("/led/rojo/off",       HTTP_GET, [](){ handleOff(PIN_LED_ROJO, "rojo"); });
  server.on("/led/rojo/toggle",    HTTP_GET, [](){ handleToggle(PIN_LED_ROJO, "rojo"); });

  server.on("/led/status",         HTTP_GET, [](){ sendJSON(ledStateJSON()); });

  // ===== RUTAS RUTINA =====
  server.on("/routine/start", HTTP_GET, [](){
    routineRunning = true;
    blinkDone = 0;
    apagarTodos();
    ledOn(PIN_LED_VERDE);
    setPhase(GREEN_STEADY);
    sendJSON("{\"ok\":true,\"running\":true}");
  });

  server.on("/routine/stop", HTTP_GET, [](){
    routineRunning = false;
    setPhase(IDLE);
    apagarTodos();
    sendJSON("{\"ok\":true,\"running\":false}");
  });

  server.on("/routine/status", HTTP_GET, [](){
    sendJSON(routineStatusJSON());
  });

  // ===== RUTA TIEMPOS =====
  server.on("/timing", HTTP_GET, [](){
    bool any = false;
    if (server.hasArg("green_ms"))  { GREEN_MS  = clampMs(server.arg("green_ms").toInt());  any = true; }
    if (server.hasArg("yellow_ms")) { YELLOW_MS = clampMs(server.arg("yellow_ms").toInt()); any = true; }
    if (server.hasArg("red_ms"))    { RED_MS    = clampMs(server.arg("red_ms").toInt());    any = true; }
    String j = "{";
    j += "\"updated\":"; j += (any ? "true" : "false"); j += ",";
    j += "\"status\":";  j += routineStatusJSON();
    j += "}";
    sendJSON(j);
  });

  server.begin();
  Serial.println("Servidor HTTP iniciado");
}

// ========= LOOP =========
void loop(){
  server.handleClient();

  if (!routineRunning) return;

  unsigned long now = millis();

  switch(phase){
    case GREEN_STEADY:
      if (now - phaseStart >= GREEN_MS){
        blinkDone = 0;
        // Asegura único verde antes del blink
        ledOn(PIN_LED_VERDE);
        ledOff(PIN_LED_AMARILLO);
        ledOff(PIN_LED_ROJO);
        // Comienza apagando para alternar
        ledOff(PIN_LED_VERDE);
        setPhase(GREEN_BLINK_OFF);
      }
      break;

    case GREEN_BLINK_OFF:
      if (now - phaseStart >= BLINK_INTERVAL_MS){
        ledOn(PIN_LED_VERDE);
        setPhase(GREEN_BLINK_ON);
      }
      break;

    case GREEN_BLINK_ON:
      if (now - phaseStart >= BLINK_INTERVAL_MS){
        ledOff(PIN_LED_VERDE);
        blinkDone++;
        if (blinkDone >= BLINK_CYCLES){
          ledOn(PIN_LED_AMARILLO);
          setPhase(YELLOW_PHASE);
        } else {
          setPhase(GREEN_BLINK_OFF);
        }
      }
      break;

    case YELLOW_PHASE:
      if (now - phaseStart >= YELLOW_MS){
        ledOff(PIN_LED_AMARILLO);
        ledOn(PIN_LED_ROJO);
        setPhase(RED_PHASE);
      }
      break;

    case RED_PHASE:
      if (now - phaseStart >= RED_MS){
        ledOff(PIN_LED_ROJO);
        ledOn(PIN_LED_VERDE);
        setPhase(GREEN_STEADY);
      }
      break;

    case IDLE:
    default:
      break;
  }
}
