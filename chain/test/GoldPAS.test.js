const { expect } = require("chai");
const crypto = require("crypto");
const { ethers, network } = require("hardhat");

function sha256Hex(text) {
  return "0x" + crypto.createHash("sha256").update(text, "utf8").digest("hex");
}

describe("GoldPAS RWA Smart Contract Suite", function () {
  async function deploySuite() {
    await network.provider.send("hardhat_reset");
    const [
      relayer,
      maker,
      checker,
      treasury,
      shariah,
      investor1,
      investor2,
      heirSon,
      heirDaughter,
      outsider,
    ] = await ethers.getSigners();

    const KYCFactory = await ethers.getContractFactory("KYCComplianceRegistry", relayer);
    const kyc = await KYCFactory.deploy();
    await kyc.waitForDeployment();

    const VaultFactory = await ethers.getContractFactory("GoldVaultRegistry", relayer);
    const vault = await VaultFactory.deploy();
    await vault.waitForDeployment();

    const TokenFactory = await ethers.getContractFactory("InstitutionalGoldToken", relayer);
    const igld = await TokenFactory.deploy(await kyc.getAddress(), await vault.getAddress());
    await igld.waitForDeployment();

    const SuccessionFactory = await ethers.getContractFactory("ShariahSuccessionExecutor", relayer);
    const succession = await SuccessionFactory.deploy(
      await kyc.getAddress(),
      await igld.getAddress()
    );
    await succession.waitForDeployment();

    await (await igld.setSuccessionExecutor(await succession.getAddress())).wait();

    return {
      kyc,
      vault,
      igld,
      succession,
      relayer,
      maker,
      checker,
      treasury,
      shariah,
      investor1,
      investor2,
      heirSon,
      heirDaughter,
      outsider,
    };
  }

  describe("1. Deterministic Nonce Deployment & Zero-Gas Relayer Parity", function () {
    it("deploys all 4 contracts at exact backend/.env addresses from nonce 0..3", async function () {
      const { kyc, vault, igld, succession, relayer } = await deploySuite();

      expect(relayer.address).to.equal("0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266");
      expect(await kyc.getAddress()).to.equal("0x5FbDB2315678afecb367f032d93F642f64180aa3");
      expect(await vault.getAddress()).to.equal("0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512");
      expect(await igld.getAddress()).to.equal("0x9fE46736679d2D9a65F0992F2272dE9f3c7fa6e0");
      expect(await succession.getAddress()).to.equal("0xCf7Ed3AccA5a467e9e704C703E8D87F634fB0Fc9");
    });

    it("accepts sequential legacy gasPrice = 0 transactions matching backend web3_client.py", async function () {
      const { kyc, vault, investor1, investor2 } = await deploySuite();

      const tx1 = await kyc.whitelistAccount(investor1.address, sha256Hex("kyc-1"), {
        type: 0,
        gasPrice: 0,
      });
      const tx2 = await kyc.whitelistAccount(investor2.address, sha256Hex("kyc-2"), {
        type: 0,
        gasPrice: 0,
      });
      const tx3 = await vault.registerVerifiedBar("ARY-KHI-2026-0001", 999900n, sha256Hex("a-1"), {
        type: 0,
        gasPrice: 0,
      });

      expect((await tx1.wait()).status).to.equal(1);
      expect((await tx2.wait()).status).to.equal(1);
      expect((await tx3.wait()).status).to.equal(1);
      expect(await kyc.isWhitelisted(investor1.address)).to.equal(true);
      expect(await kyc.isWhitelisted(investor2.address)).to.equal(true);
    });
  });

  describe("2. KYCComplianceRegistry", function () {
    it("whitelists accounts, emits AccountWhitelisted, and handles idempotent KYC refreshes", async function () {
      const { kyc, relayer, investor1 } = await deploySuite();
      const kycHash = sha256Hex("cnic:42101-1234567-2");

      expect(await kyc.isCompliant(relayer.address)).to.equal(true);
      expect(await kyc.isWhitelisted(investor1.address)).to.equal(false);
      expect(await kyc.isCompliant(investor1.address)).to.equal(false);

      await expect(kyc.whitelistAccount(investor1.address, kycHash))
        .to.emit(kyc, "AccountWhitelisted")
        .withArgs(investor1.address, kycHash, relayer.address, (v) => v > 0n);

      expect(await kyc.isWhitelisted(investor1.address)).to.equal(true);
      expect(await kyc.isCompliant(investor1.address)).to.equal(true);
      expect(await kyc.totalWhitelistedAccounts()).to.equal(2n);

      const updatedHash = sha256Hex("cnic:42101-1234567-2:renewed");
      await kyc.whitelistAccount(investor1.address, updatedHash);
      expect(await kyc.totalWhitelistedAccounts()).to.equal(2n);
      expect(await kyc.kycDocumentHashes(investor1.address)).to.equal(updatedHash);
    });

    it("freezes and unfreezes accounts and enforces operator authorization", async function () {
      const { kyc, relayer, checker, investor1, outsider } = await deploySuite();
      const kycHash = sha256Hex("cnic:investor1");

      await kyc.whitelistAccount(investor1.address, kycHash);
      await expect(kyc.setAccountFrozen(investor1.address, true))
        .to.emit(kyc, "AccountFrozenStateChanged")
        .withArgs(investor1.address, true, relayer.address, (v) => v > 0n);

      expect(await kyc.isFrozen(investor1.address)).to.equal(true);
      expect(await kyc.isCompliant(investor1.address)).to.equal(false);

      await kyc.setAccountFrozen(investor1.address, false);
      expect(await kyc.isCompliant(investor1.address)).to.equal(true);

      await expect(
        kyc.connect(outsider).whitelistAccount(outsider.address, kycHash)
      ).to.be.revertedWith("KYCRegistry: caller is not authorized operator");

      await kyc.setOperator(checker.address, true);
      await kyc.connect(checker).whitelistAccount(outsider.address, kycHash);
      expect(await kyc.isWhitelisted(outsider.address)).to.equal(true);
    });
  });

  describe("3. GoldVaultRegistry", function () {
    it("computes SHA-256 barId matching Python hashlib.sha256 and tracks verified fine gold mg", async function () {
      const { vault, relayer } = await deploySuite();
      const serial1 = "ARY-KHI-2026-0001";
      const serial2 = "PAMP-CH-2026-0002";
      const barId1 = sha256Hex(serial1);
      const barId2 = sha256Hex(serial2);

      expect(await vault.computeBarId(serial1)).to.equal(barId1);

      await expect(vault.registerVerifiedBar(serial1, 999900n, sha256Hex("assay-1")))
        .to.emit(vault, "GoldBarVerified")
        .withArgs(barId1, serial1, 999900n, sha256Hex("assay-1"), relayer.address, (v) => v > 0n);

      await vault.registerVerifiedBar(serial2, 499950n, sha256Hex("assay-2"));

      expect(await vault.isBarVerified(barId1)).to.equal(true);
      expect(await vault.isBarVerified(barId2)).to.equal(true);
      expect(await vault.totalVerifiedMilligrams()).to.equal(1499850n);
      expect(await vault.totalVerifiedFineGoldMg()).to.equal(1499850n);
      expect(await vault.totalVerifiedBars()).to.equal(2n);
      expect(await vault.getBarCount()).to.equal(2n);
      expect(await vault.getBarIdAt(0)).to.equal(barId1);
    });

    it("allows idempotent same-weight re-sync without double-counting and rejects conflicting weights", async function () {
      const { vault, outsider } = await deploySuite();
      const serial = "ARY-KHI-2026-0001";
      const assayHash = sha256Hex("assay-1");

      await vault.registerVerifiedBar(serial, 999900n, assayHash);
      await vault.registerVerifiedBar(serial, 999900n, assayHash);
      expect(await vault.totalVerifiedMilligrams()).to.equal(999900n);
      expect(await vault.totalVerifiedBars()).to.equal(1n);

      await expect(
        vault.registerVerifiedBar(serial, 500000n, assayHash)
      ).to.be.revertedWith("GoldVaultRegistry: bar already registered with different weight");

      await expect(
        vault.connect(outsider).registerVerifiedBar("PAMP-0002", 499950n, assayHash)
      ).to.be.revertedWith("GoldVaultRegistry: caller is not authorized operator");
    });
  });

  describe("4. InstitutionalGoldToken (IGLD)", function () {
    it("exposes ERC-20 metadata (18 decimals, 1g = 1e18 wei) and enforces 1:1 Proof-of-Reserve minting", async function () {
      const { kyc, vault, igld, treasury, outsider } = await deploySuite();
      await kyc.whitelistAccount(treasury.address, sha256Hex("treasury"));

      expect(await igld.name()).to.equal("Institutional Gold Token");
      expect(await igld.symbol()).to.equal("IGLD");
      expect(await igld.decimals()).to.equal(18n);

      const barId = sha256Hex("ARY-KHI-2026-0001");
      await vault.registerVerifiedBar("ARY-KHI-2026-0001", 999900n, sha256Hex("assay-1"));

      await expect(
        igld.mintAgainstBar(sha256Hex("UNVERIFIED-BAR"), treasury.address, ethers.parseUnits("1", 18))
      ).to.be.revertedWith("IGLD: gold bar not verified in vault");

      await expect(
        igld.mintAgainstBar(barId, outsider.address, ethers.parseUnits("1", 18))
      ).to.be.revertedWith("IGLD: recipient not KYC whitelisted");

      await expect(
        igld.mintAgainstBar(barId, treasury.address, ethers.parseUnits("999.9001", 18))
      ).to.be.revertedWith("IGLD: mint exceeds bar fine gold weight");

      const exactBarWei = ethers.parseUnits("999.9", 18);
      await expect(igld.mintAgainstBar(barId, treasury.address, exactBarWei))
        .to.emit(igld, "GoldMintedAgainstBar");
      expect(await igld.totalSupply()).to.equal(exactBarWei);
      expect(await igld.balanceOf(treasury.address)).to.equal(exactBarWei);
    });

    it("supports direct transfers, standard approve+transferFrom, and custodial relayer transferFrom", async function () {
      const { kyc, vault, igld, treasury, investor1, investor2, outsider } = await deploySuite();
      await kyc.whitelistAccount(treasury.address, sha256Hex("treasury"));
      await kyc.whitelistAccount(investor1.address, sha256Hex("investor1"));
      await kyc.whitelistAccount(investor2.address, sha256Hex("investor2"));

      const barId = sha256Hex("ARY-KHI-2026-0001");
      await vault.registerVerifiedBar("ARY-KHI-2026-0001", 999900n, sha256Hex("assay-1"));
      await igld.mintAgainstBar(barId, treasury.address, ethers.parseUnits("500", 18));

      // Relayer custodial transferFrom without prior approve
      await igld.transferFrom(treasury.address, investor1.address, ethers.parseUnits("100", 18));
      expect(await igld.balanceOf(investor1.address)).to.equal(ethers.parseUnits("100", 18));

      // Non-operator transferFrom requires explicit ERC-20 allowance
      await expect(
        igld
          .connect(investor2)
          .transferFrom(investor1.address, investor2.address, ethers.parseUnits("15", 18))
      ).to.be.revertedWith("IGLD: insufficient allowance");

      await igld.connect(investor1).approve(investor2.address, ethers.parseUnits("20", 18));
      await igld
        .connect(investor2)
        .transferFrom(investor1.address, investor2.address, ethers.parseUnits("15", 18));
      expect(await igld.allowance(investor1.address, investor2.address)).to.equal(
        ethers.parseUnits("5", 18)
      );
      expect(await igld.balanceOf(investor2.address)).to.equal(ethers.parseUnits("15", 18));

      // Compliance blocks unwhitelisted or frozen transfers
      await expect(
        igld.connect(investor1).transfer(outsider.address, ethers.parseUnits("1", 18))
      ).to.be.revertedWith("IGLD: recipient not KYC whitelisted");
    });

    it("burns IGLD for PKR settlement, prevents voucher replay, and blocks frozen redemptions", async function () {
      const { kyc, vault, igld, investor1 } = await deploySuite();
      await kyc.whitelistAccount(investor1.address, sha256Hex("investor1"));

      const barId = sha256Hex("ARY-KHI-2026-0001");
      await vault.registerVerifiedBar("ARY-KHI-2026-0001", 999900n, sha256Hex("assay-1"));
      await igld.mintAgainstBar(barId, investor1.address, ethers.parseUnits("50", 18));

      await expect(
        igld.burnForPKRRedemption(investor1.address, ethers.parseUnits("12.5", 18), "VCH-0001")
      ).to.emit(igld, "GoldBurnedForRedemption");

      expect(await igld.balanceOf(investor1.address)).to.equal(ethers.parseUnits("37.5", 18));
      expect(await igld.totalSupply()).to.equal(ethers.parseUnits("37.5", 18));
      expect(await igld.totalBurnedWei()).to.equal(ethers.parseUnits("12.5", 18));

      await expect(
        igld.burnForRedemption(investor1.address, ethers.parseUnits("1", 18), "VCH-0001")
      ).to.be.revertedWith("IGLD: voucher already redeemed");

      await kyc.setAccountFrozen(investor1.address, true);
      await expect(
        igld.burnForPKRRedemption(investor1.address, ethers.parseUnits("1", 18), "VCH-0002")
      ).to.be.revertedWith("IGLD: account is frozen");
    });
  });

  describe("5. ShariahSuccessionExecutor (Faraid 10,000 BPS Distribution)", function () {
    it("enforces freeze-before-split, exact 10,000 BPS Faraid sum, dust-free distribution, and replay protection", async function () {
      const { kyc, vault, igld, succession, investor1, investor2, heirSon, heirDaughter } =
        await deploySuite();

      await kyc.whitelistAccount(investor1.address, sha256Hex("deceased-investor"));
      await kyc.whitelistAccount(investor2.address, sha256Hex("wife-heir"));

      const barId = sha256Hex("ARY-KHI-2026-0001");
      await vault.registerVerifiedBar("ARY-KHI-2026-0001", 999900n, sha256Hex("assay-1"));

      // Odd fractional estate (33.3333g) to test exact remainder conservation on final heir
      const estateWei = ethers.parseUnits("33.3333", 18);
      await igld.mintAgainstBar(barId, investor1.address, estateWei);

      const heirs = [investor2.address, heirSon.address, heirDaughter.address];
      const shareBps = [1250n, 5833n, 2917n];
      const caseHash = sha256Hex("case:101:death:frc");

      await expect(
        succession.executeSuccession(investor1.address, heirs, shareBps, caseHash)
      ).to.be.revertedWith("SuccessionExecutor: deceased account must be frozen before succession");

      await kyc.setAccountFrozen(investor1.address, true);

      await expect(
        succession.executeSuccession(investor1.address, heirs, [1250n, 5833n, 2916n], caseHash)
      ).to.be.revertedWith("SuccessionExecutor: Faraid shares must sum to 10000 bps");

      await expect(
        succession.executeSuccession(investor1.address, heirs, shareBps, caseHash)
      ).to.emit(succession, "SuccessionExecuted");

      expect(await igld.balanceOf(investor1.address)).to.equal(0n);
      const totalInherited =
        (await igld.balanceOf(investor2.address)) +
        (await igld.balanceOf(heirSon.address)) +
        (await igld.balanceOf(heirDaughter.address));
      expect(totalInherited).to.equal(estateWei);
      expect(await succession.isCaseExecuted(caseHash)).to.equal(true);
      expect(await succession.totalExecutedCases()).to.equal(1n);

      await expect(
        succession.executeSuccession(investor1.address, heirs, shareBps, caseHash)
      ).to.be.revertedWith("SuccessionExecutor: succession case already executed");
    });
  });
});
