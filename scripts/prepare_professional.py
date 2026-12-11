#!/usr/bin/env python3

import argparse
import datetime
import json
import pathlib
import sys
import urllib.request
import urllib.error

from auth_client import Sessions

parser = argparse.ArgumentParser()
parser.add_argument(
    "--url",
    default="http://127.0.0.1:8082"
)
args = parser.parse_args()

url = args.url.rstrip("/")
sessions = Sessions(url)


def request(user, endpoint, body=None):

    req = urllib.request.Request(
        f"{url}/api/{endpoint}",
        data=(
            None if body is None
            else json.dumps(body).encode()
        ),
        headers={
            "Authorization": "Bearer " + sessions.token(user),
            "Content-Type": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            result = json.load(r)

            print(
                f"PASS {user} {endpoint} HTTP {r.status}",
                file=sys.stderr,
            )

            return result

    except urllib.error.HTTPError as error:
        print(
            f"FAIL {endpoint}: {error.code}",
            error.read().decode(),
            file=sys.stderr,
        )
        raise


# 1. Comprobar el despliegue actual.

status = request("ana", "identity/status")

assert status.get("schemaVersion") == 4 and "CareExchange" in status["contracts"], (
    "CareExchange no desplegado"
)

# 2. Conceder permisos clínicos temporales.

for doctor in ["garcia", "lopez", "martin", "ruiz"]:

    request(
        "ana",
        "identity/grant",
        {
            "professional": doctor,
            "days": 30
        },
    )

# 3. Crear un informe clínico sintético.

document = request(
    "garcia",
    "clinical/records",
    {
        "patient": "ana",
        "kind": "report",
        "data": {
            "title": "Informe para intercambio clínico",
            "notes": (
                "Documento sintético de validación "
                "interhospitalaria. Sin datos reales."
            ),
        },
    },
)

doc_id = document["id"]

# 4. Verificar Ethereum e IPFS.

verification = request(
    "ana",
    "clinical/verify?id=" + doc_id
)

assert verification["onChain"], (
    "Documento no confirmado en blockchain"
)

assert len(verification["replicas"]) == 2

assert all(
    replica["ok"]
    for replica in verification["replicas"]
), "Error en las réplicas IPFS"

# 5. Guardar las evidencias del nuevo escenario.

timestamp = datetime.datetime.now(
    datetime.timezone.utc
).strftime("%Y%m%d_%H%M%S_%f")

root = pathlib.Path(
    "evidencias/consortium/professional-scenarios"
) / timestamp

root.mkdir(parents=True, exist_ok=True)

scenario = {
    "revised": doc_id,
    "patient": "ana",
    "chainId": status["chainId"],
    "contracts": status["contracts"],
}

path = root / "scenario.json"

for filename, data in [
    ("scenario.json", scenario),
    ("document.json", document),
    ("verification.json", verification),
]:
    (root / filename).write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

print(path)
