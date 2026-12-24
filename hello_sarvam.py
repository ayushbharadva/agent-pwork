import os

from sarvamai import SarvamAI

client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])

response = client.chat.completions_v2(
    model="sarvam-105b",
    messages=[{"role": "user", "content": "Say hello in Hindi and English, in one line."}],
    max_tokens=1000,
)

print(response.choices[0].message.content)
