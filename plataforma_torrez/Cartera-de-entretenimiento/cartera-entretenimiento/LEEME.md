# Cartera de entretenimiento

Plataforma de analítica en tiempo real para comparar el gasto de suscripciones y el tiempo dedicado a Kindle, Netflix, YouTube, TikTok, Spotify y Twitch. Las sesiones y las notas son ficticias. Los costos pueden calcularse con precios públicos de Costa Rica, cobros ingresados en colones o las cuotas ilustrativas del informe. La plataforma funciona localmente y no requiere cuentas, claves ni exportaciones personales.

## Instalación desde cero

1. Descomprime el ZIP y abre una terminal en la carpeta `cartera-entretenimiento`. Debes ver `app.py`, `simulador.py` y `requirements.txt`.
2. Instala [Python](https://www.python.org/downloads/) si hace falta. La entrega se verificó con Python 3.14. En Windows, habilita la opción para añadir Python al PATH durante la instalación.
3. Crea el entorno virtual e instala las librerías.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**macOS o Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Puesta en marcha

Abre dos terminales en la misma carpeta. Conserva ambas abiertas mientras usas la plataforma.

| Terminal | Windows PowerShell | macOS o Linux |
| --- | --- | --- |
| 1 · Generar e insertar sesiones | `.\.venv\Scripts\python.exe simulador.py` | `.venv/bin/python simulador.py` |
| 2 · Abrir el tablero | `.\.venv\Scripts\python.exe -m streamlit run app.py` | `.venv/bin/python -m streamlit run app.py` |

Abre [http://localhost:8501](http://localhost:8501) si Streamlit no abre el navegador. Si el puerto está ocupado, usa la dirección que aparezca en la terminal. Pulsa `Ctrl+C` en cada terminal para detener los procesos.

## Ejecutar desde un IDE en Windows

La terminal integrada de Antigravity, VS Code o PyCharm puede ejecutar ambos procesos.

1. Descomprime el ZIP y abre en el IDE la carpeta interna `cartera-entretenimiento`, donde están `app.py`, `simulador.py` y `requirements.txt`.
2. Abre una terminal integrada de PowerShell y ejecuta `Test-Path .\requirements.txt`. Debe devolver `True`. Si devuelve `False` y ves la carpeta `cartera-entretenimiento` al ejecutar `Get-ChildItem -Name`, entra en ella con `cd .\cartera-entretenimiento`.
3. Si es la primera vez, prepara el entorno con los comandos de **Instalación desde cero**. En la primera terminal ejecuta `.\.venv\Scripts\python.exe .\simulador.py`.
4. Abre una segunda terminal integrada en la misma carpeta y ejecuta `.\.venv\Scripts\python.exe -m streamlit run .\app.py`.
5. Deja abiertas ambas terminales y entra a [http://localhost:8501](http://localhost:8501). Para detener la aplicación, pulsa `Ctrl+C` en cada terminal.

Si ya creaste `.venv` en la carpeta superior, compruébalo con `Test-Path ..\.venv\Scripts\python.exe`. Si devuelve `True`, puedes usar ese entorno desde la carpeta interna:

```powershell
# Instalar las dependencias si hace falta
..\.venv\Scripts\python.exe -m pip install -r .\requirements.txt

# Primera terminal
..\.venv\Scripts\python.exe .\simulador.py

# Segunda terminal
..\.venv\Scripts\python.exe -m streamlit run .\app.py
```

Si aparece `No module named streamlit`, instala `requirements.txt` con el mismo `python.exe` con el que arrancas el tablero.

