/**
 * Whitelist wallets on an already-deployed KYCComplianceRegistry (public networks).
 * Skips wallets that are already whitelisted, so it is safe to re-run.
 *
 *   SEPOLIA_RPC_URL=... RELAYER_PRIVATE_KEY=0x... WHITELIST_WALLETS=0xA,0xB \
 *   npx hardhat run scripts/whitelist-wallets.js --network sepolia
 */
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const hre = require("hardhat");

async function main() {
  const network = hre.network.name;
  const file = path.join(__dirname, "..", `deployments.${network}.json`);
  if (!fs.existsSync(file)) throw new Error(`No ${path.basename(file)} — deploy first.`);
  const dep = JSON.parse(fs.readFileSync(file, "utf8"));
  const wallets = (process.env.WHITELIST_WALLETS || "").split(",").map((w) => w.trim()).filter(Boolean);
  if (!wallets.length) throw new Error("Set WHITELIST_WALLETS to a comma-separated list of addresses.");

  const [relayer] = await hre.ethers.getSigners();
  const kyc = await hre.ethers.getContractAt("KYCComplianceRegistry", dep.contracts.KYCComplianceRegistry.address, relayer);
  dep.whitelisted = dep.whitelisted || [];

  for (const w of wallets) {
    const addr = hre.ethers.getAddress(w);
    if (await kyc.isWhitelisted(addr)) {
      console.log(`  already whitelisted ${addr}`);
      continue;
    }
    const kycHash = "0x" + crypto.createHash("sha256").update(`bootstrap:${addr}`).digest("hex");
    const r = await (await kyc.whitelistAccount(addr, kycHash)).wait();
    dep.whitelisted.push({ wallet: addr, txHash: r.hash });
    console.log(`  whitelisted ${addr}  tx ${r.hash}`);
  }
  fs.writeFileSync(file, JSON.stringify(dep, null, 2) + "\n");
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
