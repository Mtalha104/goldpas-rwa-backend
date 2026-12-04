const fs = require("fs");
const path = require("path");
const { subtask } = require("hardhat/config");
const { TASK_NODE_GET_PROVIDER } = require("hardhat/builtin-tasks/task-names");
require("@nomicfoundation/hardhat-toolbox");

const JOURNAL_DIR = path.join(__dirname, "state");
const JOURNAL_PATH = path.join(JOURNAL_DIR, "tx-journal.json");

function loadJournal() {
  if (!fs.existsSync(JOURNAL_PATH)) {
    return [];
  }
  try {
    const raw = fs.readFileSync(JOURNAL_PATH, "utf8");
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch (err) {
    console.warn("[chain-journal] Could not parse journal, starting fresh:", err.message);
    return [];
  }
}

function saveJournal(entries) {
  fs.mkdirSync(JOURNAL_DIR, { recursive: true });
  fs.writeFileSync(JOURNAL_PATH, JSON.stringify(entries, null, 2) + "\n", "utf8");
}

subtask(TASK_NODE_GET_PROVIDER).setAction(async (args, hre, runSuper) => {
  const provider = await runSuper(args);
  const journal = loadJournal();
  let isReplaying = false;

  if (journal.length > 0) {
    isReplaying = true;
    console.log(
      `[chain-journal] Replaying ${journal.length} persisted transactions from ${JOURNAL_PATH}...`
    );
    let lastReplayTs = 0;
    for (const entry of journal) {
      if (typeof entry.blockTimestamp === "number" && entry.blockTimestamp > lastReplayTs) {
        await provider.request({
          method: "evm_setNextBlockTimestamp",
          params: [entry.blockTimestamp],
        });
        lastReplayTs = entry.blockTimestamp;
      }
      await provider.request({
        method: entry.method,
        params: entry.params,
      });
    }
    const restoredBlockHex = await provider.request({ method: "eth_blockNumber", params: [] });
    console.log(
      `[chain-journal] Restored chain state cleanly at block #${parseInt(restoredBlockHex, 16)}.`
    );
    isReplaying = false;
  }

  const origRequest = provider.request.bind(provider);
  provider.request = async (reqArgs) => {
    const result = await origRequest(reqArgs);
    if (
      !isReplaying &&
      (reqArgs.method === "eth_sendRawTransaction" || reqArgs.method === "eth_sendTransaction") &&
      typeof result === "string" &&
      result.startsWith("0x")
    ) {
      try {
        const receipt = await origRequest({
          method: "eth_getTransactionReceipt",
          params: [result],
        });
        let blockTimestamp = null;
        if (receipt && receipt.blockNumber) {
          const block = await origRequest({
            method: "eth_getBlockByNumber",
            params: [receipt.blockNumber, false],
          });
          if (block && block.timestamp) {
            blockTimestamp = parseInt(block.timestamp, 16);
          }
        }
        journal.push({
          txHash: result,
          method: reqArgs.method,
          params: reqArgs.params,
          blockNumber: receipt && receipt.blockNumber ? parseInt(receipt.blockNumber, 16) : null,
          blockTimestamp,
        });
        saveJournal(journal);
      } catch (persistErr) {
        console.warn("[chain-journal] Warning persisting transaction:", persistErr.message);
      }
    }
    return result;
  };

  return provider;
});

/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: {
    version: "0.8.24",
    settings: {
      evmVersion: "paris",
      optimizer: {
        enabled: true,
        runs: 200,
      },
    },
  },
  networks: {
    hardhat: {
      chainId: 31337,
      initialDate: "2026-01-01T00:00:00.000Z",
      initialBaseFeePerGas: 0,
      gasPrice: 0,
      blockGasLimit: 30000000,
      mining: {
        auto: true,
        interval: 0,
      },
    },
    localhost: {
      url: "http://127.0.0.1:8545",
      chainId: 31337,
      gasPrice: 0,
    },
    // Public testnet. Set SEPOLIA_RPC_URL (Alchemy/Infura) and RELAYER_PRIVATE_KEY in your shell.
    ...(process.env.SEPOLIA_RPC_URL
      ? {
          sepolia: {
            url: process.env.SEPOLIA_RPC_URL,
            chainId: 11155111,
            accounts: process.env.RELAYER_PRIVATE_KEY ? [process.env.RELAYER_PRIVATE_KEY] : [],
          },
        }
      : {}),
  },
  paths: {
    sources: "./contracts",
    tests: "./test",
    cache: "./cache",
    artifacts: "./artifacts",
  },
};
