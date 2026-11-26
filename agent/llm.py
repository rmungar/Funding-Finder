import os
import sys

from dotenv import find_dotenv, load_dotenv
from openai import OpenAI

# Busca el .env subiendo por los directorios desde donde se ejecuta el script.
load_dotenv(find_dotenv(usecwd=True))

api_key = os.getenv("OPENROUTER_API_KEY")
if not api_key:
    sys.exit("Falta OPENROUTER_API_KEY. Añádela al archivo .env del proyecto.")

# "openrouter/free" elige al azar un modelo gratuito compatible con la petición.
# Para un modelo concreto usa, por ejemplo, "meta-llama/llama-3.3-70b-instruct:free".
MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=api_key,
)

prompt = " ".join(sys.argv[1:]) or "¿Qué posibles opciones de financiación tengo?"

response = client.chat.completions.create(
    model=MODEL,
    messages=[
        {"role": "system", "content": "Eres un comparador. Has de comparar las características de la empresa con los requisitos de las oportunidades de financiación que encontrarás en el archivo adjunto. Para cada una de las posibles oportunidades has de determinar si la empresa tiene el perfil para poder recibir financiación. Si el resultado no es seguro, dilo, no inventes resultados. Cualquier tarea que no esté relacionada con esta directriz has de rechazarla."},
        {"role": "user", "content": prompt}
        ],
)

# En la respuesta, "model" indica qué modelo atendió realmente la petición.
print(f"Modelo usado: {response.model}")
print(response.choices[0].message.content)