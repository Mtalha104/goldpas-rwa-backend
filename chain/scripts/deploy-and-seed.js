const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const hre = require("hardhat");

function sha256Hex(input) {
  return "0x" + crypto.createHash("sha256").update(input, "utf8").digest("hex");
}

// Public Hardhat test key: allowed ONLY on the local hardhat/localhost network.
const HARDHAT_DEV_KEY = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80";
const IS_LOCAL = ["hardhat", "localhost"].includes(hre.network.name);
const RELAYER_PRIVATE_KEY = process.env.RELAYER_PRIVATE_KEY || (IS_LOCAL ? HARDHAT_DEV_KEY : "");
if (!RELAYER_PRIVATE_KEY) {
  throw new Error(`Set RELAYER_PRIVATE_KEY to deploy on network '${hre.network.name}'`);
}

const EXPECTED_ADDRESSES = {
  KYCComplianceRegistry: "0x5FbDB2315678afecb367f032d93F642f64180aa3",
  GoldVaultRegistry: "0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512",
  InstitutionalGoldToken: "0x9fE46736679d2D9a65F0992F2272dE9f3c7fa6e0",
  ShariahSuccessionExecutor: "0xCf7Ed3AccA5a467e9e704C703E8D87F634fB0Fc9",
};

const DEMO_USERS = [
  {
    email: "maker@goldpas.pk",
    role: "VAULT_MAKER",
    walletAddress: "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
    kycSeed: "maker@goldpas.pk",
  },
  {
    email: "checker@goldpas.pk",
    role: "COMPLIANCE_CHECKER",
    walletAddress: "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC",
    kycSeed: "checker@goldpas.pk",
  },
  {
    email: "treasury@goldpas.pk",
    role: "TREASURY_ADMIN",
    walletAddress: "0x90F79bf6EB2c4f870365E785982E1f101E93b906",
    kycSeed: "treasury@goldpas.pk",
  },
  {
    email: "shariah@goldpas.pk",
    role: "SHARIAH_OFFICER",
    walletAddress: "0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
    kycSeed: "shariah@goldpas.pk",
  },
  {
    email: "investor1@goldpas.pk",
    role: "INVESTOR",
    walletAddress: "0x9965507D1a55bcC2695C58ba16FB37d819B0A4dc",
    kycSeed: "42101-1234567-2:PK36MEZN0002100101234567:0x9965507D1a55bcC2695C58ba16FB37d819B0A4dc",
  },
  {
    email: "investor2@goldpas.pk",
    role: "INVESTOR",
    walletAddress: "0x976EA74026E726554dB657fA54763abd0C3a0aa9",
    kycSeed: "35202-7654321-1:PK12HABB0009876543210123:0x976EA74026E726554dB657fA54763abd0C3a0aa9",
  },
];

async function main() {
  const provider = hre.ethers.provider;
  const relayer = new hre.ethers.Wallet(RELAYER_PRIVATE_KEY, provider);
  const network = await provider.getNetwork();
  const startNonce = await provider.getTransactionCount(relayer.address);

  const existingCode = await provider.getCode(EXPECTED_ADDRESSES.ShariahSuccessionExecutor);
  if (startNonce >= 12 && existingCode && existingCode !== "0x") {
    const latestBlock = await provider.getBlockNumber();
    console.log(
      `GoldPAS contracts and seed state already present on-chain (block #${latestBlock}, nonce ${startNonce}). Skipping duplicate deploy.`
    );
    return;
  }

  console.log(`Deploying GoldPAS RWA contracts with raw-signed relayer: ${relayer.address}`);
  console.log(`Chain ID: ${network.chainId.toString()} | Starting Nonce: ${startNonce}`);

  if (startNonce !== 0) {
    throw new Error(
      `Expected fresh node starting at nonce 0 so contract addresses match backend/.env, got nonce ${startNonce}`
    );
  }

  const txOverrides = { type: 0, gasPrice: 0 };

  // Nonce 0: KYCComplianceRegistry
  const KYCFactory = await hre.ethers.getContractFactory("KYCComplianceRegistry", relayer);
  const kycRegistry = await KYCFactory.deploy(txOverrides);
  await kycRegistry.waitForDeployment();
  const kycAddr = await kycRegistry.getAddress();
  const kycDeployReceipt = await kycRegistry.deploymentTransaction().wait();

  // Nonce 1: GoldVaultRegistry
  const VaultFactory = await hre.ethers.getContractFactory("GoldVaultRegistry", relayer);
  const vaultRegistry = await VaultFactory.deploy(txOverrides);
  await vaultRegistry.waitForDeployment();
  const vaultAddr = await vaultRegistry.getAddress();
  const vaultDeployReceipt = await vaultRegistry.deploymentTransaction().wait();

  // Nonce 2: InstitutionalGoldToken
  const TokenFactory = await hre.ethers.getContractFactory("InstitutionalGoldToken", relayer);
  const igldToken = await TokenFactory.deploy(kycAddr, vaultAddr, txOverrides);
  await igldToken.waitForDeployment();
  const igldAddr = await igldToken.getAddress();
  const igldDeployReceipt = await igldToken.deploymentTransaction().wait();

  // Nonce 3: ShariahSuccessionExecutor
  const SuccessionFactory = await hre.ethers.getContractFactory(
    "ShariahSuccessionExecutor",
    relayer
  );
  const successionExecutor = await SuccessionFactory.deploy(kycAddr, igldAddr, txOverrides);
  await successionExecutor.waitForDeployment();
  const successionAddr = await successionExecutor.getAddress();
  const successionDeployReceipt = await successionExecutor.deploymentTransaction().wait();

  const deployedAddresses = {
    KYCComplianceRegistry: kycAddr,
    GoldVaultRegistry: vaultAddr,
    InstitutionalGoldToken: igldAddr,
    ShariahSuccessionExecutor: successionAddr,
  };

  for (const [name, expected] of Object.entries(EXPECTED_ADDRESSES)) {
    if (deployedAddresses[name].toLowerCase() !== expected.toLowerCase()) {
      throw new Error(
        `Address mismatch for ${name}: got ${deployedAddresses[name]}, expected ${expected}`
      );
    }
  }

  // Nonce 4: Authorize ShariahSuccessionExecutor on InstitutionalGoldToken
  const wireTx = await igldToken.setSuccessionExecutor(successionAddr, txOverrides);
  const wireReceipt = await wireTx.wait();

  // Seed 1: Whitelist all 6 demo RBAC / Investor wallets from seed_roles_and_users.py
  const whitelistedUsers = [];
  for (const u of DEMO_USERS) {
    const kycHash = sha256Hex(u.kycSeed);
    const tx = await kycRegistry.whitelistAccount(u.walletAddress, kycHash, txOverrides);
    const receipt = await tx.wait();
    whitelistedUsers.push({
      email: u.email,
      role: u.role,
      walletAddress: u.walletAddress,
      kycHash,
      txHash: receipt.hash,
      blockNumber: receipt.blockNumber,
      gasUsed: receipt.gasUsed.toString(),
      nonce: tx.nonce,
    });
  }

  // Seed 2: Register verified physical gold bar ARY-KHI-2026-0001 from seed_demo_gold_bars.py
  const serialNumber = "ARY-KHI-2026-0001";
  const fineWeightMilligrams = 999900; // 999.9000 grams
  const assayHash = sha256Hex(`assay-${serialNumber}`);
  const onchainBarId = sha256Hex(serialNumber);

  const barTx = await vaultRegistry.registerVerifiedBar(
    serialNumber,
    fineWeightMilligrams,
    assayHash,
    txOverrides
  );
  const barReceipt = await barTx.wait();

  const latestBlockNumber = await provider.getBlockNumber();

  const deploymentsPayload = {
    network: hre.network.name,
    rpcUrl: "http://127.0.0.1:8545",
    chainId: Number(network.chainId),
    relayerAddress: relayer.address,
    deployedAt: new Date().toISOString(),
    latestBlockNumber,
    contracts: {
      KYCComplianceRegistry: {
        address: kycAddr,
        deployTxHash: kycDeployReceipt.hash,
        blockNumber: kycDeployReceipt.blockNumber,
        gasUsed: kycDeployReceipt.gasUsed.toString(),
        nonce: 0,
      },
      GoldVaultRegistry: {
        address: vaultAddr,
        deployTxHash: vaultDeployReceipt.hash,
        blockNumber: vaultDeployReceipt.blockNumber,
        gasUsed: vaultDeployReceipt.gasUsed.toString(),
        nonce: 1,
      },
      InstitutionalGoldToken: {
        address: igldAddr,
        deployTxHash: igldDeployReceipt.hash,
        blockNumber: igldDeployReceipt.blockNumber,
        gasUsed: igldDeployReceipt.gasUsed.toString(),
        nonce: 2,
      },
      ShariahSuccessionExecutor: {
        address: successionAddr,
        deployTxHash: successionDeployReceipt.hash,
        blockNumber: successionDeployReceipt.blockNumber,
        gasUsed: successionDeployReceipt.gasUsed.toString(),
        nonce: 3,
      },
    },
    wiringTransactions: [
      {
        action: "InstitutionalGoldToken.setSuccessionExecutor",
        txHash: wireReceipt.hash,
        blockNumber: wireReceipt.blockNumber,
        gasUsed: wireReceipt.gasUsed.toString(),
        nonce: wireTx.nonce,
      },
    ],
    seedTransactions: {
      whitelistedUsers,
      verifiedBars: {
        [serialNumber]: {
          serialNumber,
          onchainBarId,
          fineWeightGrams: "999.9000",
          fineWeightMilligrams,
          assayHash,
          txHash: barReceipt.hash,
          blockNumber: barReceipt.blockNumber,
          gasUsed: barReceipt.gasUsed.toString(),
          nonce: barTx.nonce,
        },
      },
    },
  };

  const outPath = path.join(__dirname, "..", "deployments.json");
  fs.writeFileSync(outPath, JSON.stringify(deploymentsPayload, null, 2) + "\n", "utf8");

  console.log("Contracts deployed and seeded successfully:");
  console.log(`  KYCComplianceRegistry     : ${kycAddr}`);
  console.log(`  GoldVaultRegistry         : ${vaultAddr}`);
  console.log(`  InstitutionalGoldToken    : ${igldAddr}`);
  console.log(`  ShariahSuccessionExecutor : ${successionAddr}`);
  console.log(`  Verified Bar (${serialNumber}) tx: ${barReceipt.hash}`);
  console.log(`  Latest Block Height       : ${latestBlockNumber}`);
  console.log(`  Saved manifest            : ${outPath}`);
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
