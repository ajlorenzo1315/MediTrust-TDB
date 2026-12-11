module.exports = {
  solidity: {
    version: "0.8.24",

    settings: {
      optimizer: {
        enabled: true,
        runs: 200
      },

      viaIR: true,
      evmVersion: "paris"
    }
  },

  networks: {
    hardhat: {
      chainId: 31347,
      hardfork: "shanghai",
      blockGasLimit: 30000000,

      accounts: {
        mnemonic:
          "test test test test test test test test test test test junk",

        count: 15,

        accountsBalance:
          "1000000000000000000000"
      }
    }
  }
};
