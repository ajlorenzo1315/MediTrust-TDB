import { JsonRpcProvider } from "ethers";

export class StableRpcProvider extends JsonRpcProvider {
    constructor(url) {
        super(url, undefined, {
            cacheTimeout: -1,
            pollingInterval: 1000,
            batchMaxCount: 1
        });

        this.rpcUrl = url;
    }

    async _send(payload) {
        const method = Array.isArray(payload)
            ? payload.map(p => p.method).join(", ")
            : payload.method;

        try {
            const response = await fetch(this.rpcUrl, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Connection": "close"
                },
                body: JSON.stringify(payload),
                signal: AbortSignal.timeout(60000)
            });

            if (!response.ok) {
                throw new Error(
                    `RPC HTTP ${response.status}`
                );
            }

            const result = await response.json();

            return Array.isArray(result)
                ? result
                : [result];

        } catch (error) {
            console.error(
                `[RPC ERROR] ${method}`,
                error.message,
                error.cause || ""
            );

            throw error;
        }
    }
}

export function createProvider() {
    return new StableRpcProvider(
        process.env.RPC_URL || "http://chain:8545"
    );
}
