from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt

root = Path("evidencias")
out = root / "plots"
out.mkdir(exist_ok=True)

files = list(root.rglob("summary.csv"))

for file in files:
    print("Resultados encontrados:", file)

gas_file = root / "blockchain/transactions.csv"

if gas_file.exists():
    df = pd.read_csv(gas_file)

    print("\nRESUMEN BLOCKCHAIN")
    print(df["gas_used"].describe())
    print("Transacciones:", len(df))
    print("Gas total:", df["gas_used"].sum())

    plt.figure(figsize=(12, 5))
    plt.plot(df["block"], df["gas_used"], ".-")
    plt.xlabel("Bloque")
    plt.ylabel("Gas consumido")
    plt.title("Consumo de gas por transacción")
    plt.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(out / "gas_transactions.png", dpi=250)
    plt.close()

    plt.figure(figsize=(10, 5))
    plt.hist(df["gas_used"], bins=25)
    plt.xlabel("Gas consumido")
    plt.ylabel("Número de transacciones")
    plt.title("Distribución del consumo de gas")
    plt.tight_layout()
    plt.savefig(out / "gas_distribution.png", dpi=250)
    plt.close()

    grouped = (
        df.groupby("to")["gas_used"]
        .agg(["count", "mean", "sum"])
    )

    grouped.to_csv(out / "gas_by_contract.csv")

    grouped["sum"].plot(
        kind="barh",
        figsize=(11, 6)
    )

    plt.xlabel("Gas acumulado")
    plt.title("Consumo por dirección de destino")
    plt.tight_layout()
    plt.savefig(out / "gas_by_contract.png", dpi=250)
    plt.close()

    print(grouped)

print("\nGráficas guardadas en:", out)
