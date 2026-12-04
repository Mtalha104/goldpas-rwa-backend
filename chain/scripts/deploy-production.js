/**
 * Production / public-testnet deployment for Amanat.
 *
 *   SEPOLIA_RPC_URL=... RELAYER_PRIVATE_KEY=0x... \
 *   WHITELIST_WALLETS=0xTreasury,0xOther \
 *   npx hardhat run scripts/deploy-production.js --network sepolia
 *
 * - Deploys the 4 contracts with the relayer as owner + operator.
 * - Wires the token to the succession executor.
 * - Whitelists the wallets in WHITELIST_WALLETS (at least the Treasury wallet,
 *   which receives newly minted IGLD). Investors are whitelisted later by the
 *   backend when Compliance approves their KYC.
 * - Writes deployments.<network>.json for the backend (or copy the addresses
 *   into the backend's environment variables).
 * No demo data is seeded.
 */
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const hre = require("hardhat");

async function main() {
  const network = hre.network.name;
  if (["hardhat", "localhost"].includes(network)) {
    throw new Error("Use scripts/deploy-and-seed.js for the local chain.");
  }
  const [relayer] = await hre.ethers.getSigners();
  if (!relayer) throw new Error("No signer: set RELAYER_PRIVATE_KEY.");
  const { chainId } = await hre.ethers.provider.getNetwork();
  const balance = await hre.ethers.provider.getBalance(relayer.address);
  console.log(`Network ${network} (chain ${chainId}) · relayer ${relayer.address} · balance ${hre.ethers.formatEther(balance)} ETH`);
  if (balance === 0n) throw new Error("Relayer has no ETH for gas. Fund it from a Sepolia faucet first.");

  const deploy = async (name, args = []) => {
    const factory = await hre.ethers.getContractFactory(name, relayer);
    const c = await factory.deploy(...args);
    const receipt = await c.deploymentTransaction().wait();
    const address = await c.getAddress();
    console.log(`  ${name} -> ${address} (block ${receipt.blockNumber})`);
    return { c, address, receipt };
  };

  const kyc = await deploy("KYCComplianceRegistry");
  const vault = await deploy("GoldVaultRegistry");
  const token = await deploy("InstitutionalGoldToken", [kyc.address, vault.address]);
  const succession = await deploy("ShariahSuccessionExecutor", [kyc.address, token.address]);

  await (await token.c.setSuccessionExecutor(succession.address)).wait();
  console.log("  Token wired to succession executor");

  const wallets = (process.env.WHITELIST_WALLETS || "")
    .split(",")
    .map((w) => w.trim())
    .filter(Boolean);
  const whitelisted = [];
  for (const w of wallets) {
    const addr = hre.ethers.getAddress(w);
    const kycHash = "0x" + crypto.createHash("sha256").update(`bootstrap:${addr}`).digest("hex");
    const r = await (await kyc.c.whitelistAccount(addr, kycHash)).wait();
    whitelisted.push({ wallet: addr, txHash: r.hash });
    console.log(`  Whitelisted ${addr}`);
  }

  const entry = (x) => ({
    address: x.address,
    deployTxHash: x.receipt.hash,
    blockNumber: x.receipt.blockNumber,
    gasUsed: x.receipt.gasUsed.toString(),
  });
  const payload = {
    network,
    chainId: Number(chainId),
    relayerAddress: relayer.address,
    deployedAt: new Date().toISOString(),
    contracts: {
      KYCComplianceRegistry: entry(kyc),
      GoldVaultRegistry: entry(vault),
      InstitutionalGoldToken: entry(token),
      ShariahSuccessionExecutor: entry(succession),
    },
    whitelisted,
  };
  const out = path.join(__dirname, "..", `deployments.${network}.json`);
  fs.writeFileSync(out, JSON.stringify(payload, null, 2) + "\n");
  console.log(`\nWrote ${out}\n\nSet these on the backend (Vercel env vars):`);
  console.log(`  CHAIN_ID=${Number(chainId)}`);
  console.log(`  KYC_COMPLIANCE_REGISTRY_ADDRESS=${kyc.address}`);
  console.log(`  GOLD_VAULT_REGISTRY_ADDRESS=${vault.address}`);
  console.log(`  INSTITUTIONAL_GOLD_TOKEN_ADDRESS=${token.address}`);
  console.log(`  SHARIAH_SUCCESSION_EXECUTOR_ADDRESS=${succession.address}`);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
