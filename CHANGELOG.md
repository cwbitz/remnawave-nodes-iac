# Changelog

## [8.1.3](https://github.com/cwbitz/remnawave-nodes-iac/compare/v8.1.2...v8.1.3) (2026-12-26)


### Bug Fixes

* **bootstrap:** add admin as the last SSH bootstrap identity ([#32](https://github.com/cwbitz/remnawave-nodes-iac/issues/32)) ([e3d987f](https://github.com/cwbitz/remnawave-nodes-iac/commit/e3d987f6cc252b03fce09df61db1d93a7d485188))

## [8.1.2](https://github.com/cwbitz/remnawave-nodes-iac/compare/v8.1.1...v8.1.2) (2026-12-26)


### Documentation

* standardize README Quick Start and target reference ([#30](https://github.com/cwbitz/remnawave-nodes-iac/issues/30)) ([ebe7fa2](https://github.com/cwbitz/remnawave-nodes-iac/commit/ebe7fa2a5013753d31b3d2dccb3ee8c1fc3b1857))

## [8.1.1](https://github.com/cwbitz/remnawave-nodes-iac/compare/v8.1.0...v8.1.1) (2026-12-26)


### Documentation

* refresh README make target documentation ([#28](https://github.com/cwbitz/remnawave-nodes-iac/issues/28)) ([d8e1ba1](https://github.com/cwbitz/remnawave-nodes-iac/commit/d8e1ba1579f9394170175cb5220e054221630538))

## [8.1.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v8.0.1...v8.1.0) (2026-12-25)


### Features

* **vault:** enforce rotate policy, add make set, and converge PAM passwords ([#26](https://github.com/cwbitz/remnawave-nodes-iac/issues/26)) ([8db07b1](https://github.com/cwbitz/remnawave-nodes-iac/commit/8db07b11ea05d9474b5c8d173b84beeb0540bbc3))

## [8.0.1](https://github.com/cwbitz/remnawave-nodes-iac/compare/v8.0.0...v8.0.1) (2026-12-23)


### Bug Fixes

* **bootstrap:** resolve admin username and make probe idempotent ([#24](https://github.com/cwbitz/remnawave-nodes-iac/issues/24)) ([f368767](https://github.com/cwbitz/remnawave-nodes-iac/commit/f3687678776e623f8e1c5b48dae2717cd76d9789))

## [8.0.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v7.0.2...v8.0.0) (2026-12-23)


### ⚠ BREAKING CHANGES

* **users:** migrate admin account schema and make bootstrap idempotent
* **config:** standardize project enable switches to enable

### Features

* **users:** migrate admin account schema and make bootstrap idempotent ([5aa559b](https://github.com/cwbitz/remnawave-nodes-iac/commit/5aa559bf310ecdb5993a5b6bcc37660ab264b0fb))


### Code Refactoring

* **config:** standardize project enable switches to enable ([57326e0](https://github.com/cwbitz/remnawave-nodes-iac/commit/57326e05e7ba1604b730467e6f4d365452780be6))

## [7.0.2](https://github.com/cwbitz/remnawave-nodes-iac/compare/v7.0.1...v7.0.2) (2026-12-23)


### Documentation

* **make:** align lint, test and tag documentation ([#17](https://github.com/cwbitz/remnawave-nodes-iac/issues/17)) ([b7a0425](https://github.com/cwbitz/remnawave-nodes-iac/commit/b7a04256ecf1964cee7a37139cbd61566519168a))
* **monitoring:** document Alloy push model and pinned CrowdSec packages ([#16](https://github.com/cwbitz/remnawave-nodes-iac/issues/16)) ([a704036](https://github.com/cwbitz/remnawave-nodes-iac/commit/a70403612f1ab12600985295d0e7d93d07315b38))
* **users:** align account, vault and rotate documentation ([#15](https://github.com/cwbitz/remnawave-nodes-iac/issues/15)) ([2d161aa](https://github.com/cwbitz/remnawave-nodes-iac/commit/2d161aa0f7ed54994c51945754d2b52356e4953d))

## [7.0.1](https://github.com/cwbitz/remnawave-nodes-iac/compare/v7.0.0...v7.0.1) (2026-12-21)


### Bug Fixes

* **monitoring:** resolve central endpoints through overlay DNS ([#13](https://github.com/cwbitz/remnawave-nodes-iac/issues/13)) ([9e856ad](https://github.com/cwbitz/remnawave-nodes-iac/commit/9e856ad4848aa52af421085247805be2daac1b9d))

## [7.0.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v6.1.0...v7.0.0) (2026-12-21)


### ⚠ BREAKING CHANGES

* **vault:** rename user password keys to vault_user_* ([#5](https://github.com/cwbitz/remnawave-nodes-iac/issues/5))

### Bug Fixes

* **bootstrap:** hide secret-bearing probe results ([#8](https://github.com/cwbitz/remnawave-nodes-iac/issues/8)) ([c73bda3](https://github.com/cwbitz/remnawave-nodes-iac/commit/c73bda39494b8a465f58305d4ca139353a46e2f7))
* **make:** harden SSH host-key refresh ([#7](https://github.com/cwbitz/remnawave-nodes-iac/issues/7)) ([098054b](https://github.com/cwbitz/remnawave-nodes-iac/commit/098054bd651bfa9a70cbd92b309c4da6383741c2))
* **monitoring:** make convergence check-safe and reconcile the firewall bouncer ([#10](https://github.com/cwbitz/remnawave-nodes-iac/issues/10)) ([033dba6](https://github.com/cwbitz/remnawave-nodes-iac/commit/033dba69521e610b3593cbb0ca2f05b3705390a0))
* **scripts:** report effective inventory address on conflict ([#6](https://github.com/cwbitz/remnawave-nodes-iac/issues/6)) ([da78499](https://github.com/cwbitz/remnawave-nodes-iac/commit/da78499204422995c059302c89c8acfe03f424d2))
* **vault:** write the encrypted vault atomically ([#9](https://github.com/cwbitz/remnawave-nodes-iac/issues/9)) ([7e8e72e](https://github.com/cwbitz/remnawave-nodes-iac/commit/7e8e72e6702ba047054850e25f54689ec2b435e7))


### Code Refactoring

* **vault:** rename user password keys to vault_user_* ([#5](https://github.com/cwbitz/remnawave-nodes-iac/issues/5)) ([e9738a3](https://github.com/cwbitz/remnawave-nodes-iac/commit/e9738a3eacd8a3b62400baf2cc672d6f5920f53d))

## [6.1.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v6.0.1...v6.1.0) (2026-12-21)


### Features

* **firewall:** retire the host firewall when disabled ([#3](https://github.com/cwbitz/remnawave-nodes-iac/issues/3)) ([95997a7](https://github.com/cwbitz/remnawave-nodes-iac/commit/95997a751fdb56b0ed2a8c219e81122fbbd672f1))

## [6.0.1](https://github.com/cwbitz/remnawave-nodes-iac/compare/v6.0.0...v6.0.1) (2026-12-21)


### Miscellaneous Chores

* release 6.0.1 ([d8404bb](https://github.com/cwbitz/remnawave-nodes-iac/commit/d8404bb463b0cef1d88b41dcd5c08b47d9fff7e2))

## [6.0.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v5.1.1...v6.0.0) (2026-12-21)


### ⚠ BREAKING CHANGES

* **make:** REBUILD=1 is replaced by FORCE=1.

### Features

* **make:** add rotate command for generated vault secrets ([#71](https://github.com/cwbitz/remnawave-nodes-iac/issues/71)) ([cd56f06](https://github.com/cwbitz/remnawave-nodes-iac/commit/cd56f0689d01b0a8d9f9afe52a25e36e9675fb48))


### Bug Fixes

* **make:** reject unsupported command-line variables ([#72](https://github.com/cwbitz/remnawave-nodes-iac/issues/72)) ([4dca1a2](https://github.com/cwbitz/remnawave-nodes-iac/commit/4dca1a28115c5c7c1d7396411e2dff590b1fab93))


### Code Refactoring

* **make:** unify rebuild and host-key overrides under FORCE=1 ([#69](https://github.com/cwbitz/remnawave-nodes-iac/issues/69)) ([13973ad](https://github.com/cwbitz/remnawave-nodes-iac/commit/13973ad58ef0b790a6f53173abf04dbc85599f79))

## [5.1.1](https://github.com/cwbitz/remnawave-nodes-iac/compare/v5.1.0...v5.1.1) (2026-12-21)


### Bug Fixes

* **make:** retry ssh-keyscan before failing host key verification ([#67](https://github.com/cwbitz/remnawave-nodes-iac/issues/67)) ([9522703](https://github.com/cwbitz/remnawave-nodes-iac/commit/9522703f9f71281c0310f8ec9486693d44c41778))

## [5.1.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v5.0.5...v5.1.0) (2026-12-19)


### Features

* **update:** add guarded image update workflow ([#65](https://github.com/cwbitz/remnawave-nodes-iac/issues/65)) ([13d3b4b](https://github.com/cwbitz/remnawave-nodes-iac/commit/13d3b4b082d74eec46eef60dd017f56c40ea0996))

## [5.0.5](https://github.com/cwbitz/remnawave-nodes-iac/compare/v5.0.4...v5.0.5) (2026-12-18)


### Bug Fixes

* **renovate:** track image pins in role vars ([#57](https://github.com/cwbitz/remnawave-nodes-iac/issues/57)) ([564bdd7](https://github.com/cwbitz/remnawave-nodes-iac/commit/564bdd79e7e7114c69d5ea5b5a51a74b62aa500b))

## [5.0.4](https://github.com/cwbitz/remnawave-nodes-iac/compare/v5.0.3...v5.0.4) (2026-12-18)


### Bug Fixes

* **monitoring:** converge the CrowdSec blocklist importer ([#56](https://github.com/cwbitz/remnawave-nodes-iac/issues/56)) ([b89b97d](https://github.com/cwbitz/remnawave-nodes-iac/commit/b89b97d42b18e48e623448f6b36b64e53e14c34c))

## [5.0.3](https://github.com/cwbitz/remnawave-nodes-iac/compare/v5.0.2...v5.0.3) (2026-12-18)


### Bug Fixes

* **monitoring:** bind the CrowdSec LAPI to the overlay ([#55](https://github.com/cwbitz/remnawave-nodes-iac/issues/55)) ([35e0d90](https://github.com/cwbitz/remnawave-nodes-iac/commit/35e0d909d734257f24fc00d9e62c91377964fa76))

## [5.0.2](https://github.com/cwbitz/remnawave-nodes-iac/compare/v5.0.1...v5.0.2) (2026-12-18)


### Bug Fixes

* **sshd:** accept the effective prohibit-password root policy ([#54](https://github.com/cwbitz/remnawave-nodes-iac/issues/54)) ([ccef729](https://github.com/cwbitz/remnawave-nodes-iac/commit/ccef729b753a520291811181d21bff286c10c920))

## [5.0.1](https://github.com/cwbitz/remnawave-nodes-iac/compare/v5.0.0...v5.0.1) (2026-12-18)


### Bug Fixes

* **bootstrap:** stage SSH probe credentials in a private file ([#53](https://github.com/cwbitz/remnawave-nodes-iac/issues/53)) ([e4e4325](https://github.com/cwbitz/remnawave-nodes-iac/commit/e4e43253d9382bc83c004b5d59c6bcc382554a37))
* **bootstrap:** wait for apt locks and recover a corrupt cache ([#52](https://github.com/cwbitz/remnawave-nodes-iac/issues/52)) ([c849b9e](https://github.com/cwbitz/remnawave-nodes-iac/commit/c849b9e3dfbd8f069442ecf888fbd2adcc624466))

## [5.0.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v4.1.0...v5.0.0) (2026-12-17)


### ⚠ BREAKING CHANGES

* **access:** adopt the shared users and sshd policy contract ([#46](https://github.com/cwbitz/remnawave-nodes-iac/issues/46))

### Features

* **access:** adopt the shared users and sshd policy contract ([#46](https://github.com/cwbitz/remnawave-nodes-iac/issues/46)) ([12b2951](https://github.com/cwbitz/remnawave-nodes-iac/commit/12b295100fb2899b2b7e3e03793d7bfa7e9fa9b4))


### Bug Fixes

* **bootstrap:** follow symlinked IANA timezone zones ([#48](https://github.com/cwbitz/remnawave-nodes-iac/issues/48)) ([c7ee9da](https://github.com/cwbitz/remnawave-nodes-iac/commit/c7ee9da73d9bee1cead4dfdaf47827d695e9e4da))
* **ci:** treat pre-1.0 minor bumps as potentially breaking ([#44](https://github.com/cwbitz/remnawave-nodes-iac/issues/44)) ([f7907e4](https://github.com/cwbitz/remnawave-nodes-iac/commit/f7907e4571eb11dce70b61fc35012a39ed746ad6))
* **knobs:** reject unknown operator knob keys ([#49](https://github.com/cwbitz/remnawave-nodes-iac/issues/49)) ([0062129](https://github.com/cwbitz/remnawave-nodes-iac/commit/0062129ec00bb63c2a6d05c0851a7b68baccf92e))
* **monitoring:** bind monitoring listeners to the overlay and loopback ([#47](https://github.com/cwbitz/remnawave-nodes-iac/issues/47)) ([289471e](https://github.com/cwbitz/remnawave-nodes-iac/commit/289471e77f52362d2aa1f501a9059517f6b25a6c))
* **vault:** fail view and edit with recovery guidance when the vault is missing ([#50](https://github.com/cwbitz/remnawave-nodes-iac/issues/50)) ([5d1315f](https://github.com/cwbitz/remnawave-nodes-iac/commit/5d1315f9cc762b8281cc4299d23c05c18c4ef0d1))

## [4.1.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v4.0.2...v4.1.0) (2026-12-10)


### Features

* **bootstrap:** gate the kernel IPv6 switches a dual-stack listener needs ([#42](https://github.com/cwbitz/remnawave-nodes-iac/issues/42)) ([1b05b02](https://github.com/cwbitz/remnawave-nodes-iac/commit/1b05b021c4331bbaf6c83d733b5c7e5901b4dcec))

## [4.0.2](https://github.com/cwbitz/remnawave-nodes-iac/compare/v4.0.1...v4.0.2) (2026-12-09)


### Bug Fixes

* **scripts:** resolve the ansible interpreter from either ansible binary ([#40](https://github.com/cwbitz/remnawave-nodes-iac/issues/40)) ([1fe364c](https://github.com/cwbitz/remnawave-nodes-iac/commit/1fe364c700e4423366b0f39331eb283cb5330c1a))

## [4.0.1](https://github.com/cwbitz/remnawave-nodes-iac/compare/v4.0.0...v4.0.1) (2026-12-09)


### Bug Fixes

* **vault:** read vaults through the Ansible vault API ([#37](https://github.com/cwbitz/remnawave-nodes-iac/issues/37)) ([1418796](https://github.com/cwbitz/remnawave-nodes-iac/commit/1418796360663597c052ed412e98e19269b9b668))

## [4.0.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v3.0.0...v4.0.0) (2026-11-21)


### ⚠ BREAKING CHANGES

* **monitoring:** take the Prometheus write endpoint as a base URL ([#33](https://github.com/cwbitz/remnawave-nodes-iac/issues/33))
* **inventory:** adopt the shared host-knob and bootstrap contract ([#32](https://github.com/cwbitz/remnawave-nodes-iac/issues/32))

### Features

* **monitoring:** verify the Alloy push and add a local ack receiver ([#34](https://github.com/cwbitz/remnawave-nodes-iac/issues/34)) ([a965f33](https://github.com/cwbitz/remnawave-nodes-iac/commit/a965f33cf5efff4fcd9a80a76889e22f3bda5a4b))
* **remnanode:** add a test-only switch to skip the readiness check ([#31](https://github.com/cwbitz/remnawave-nodes-iac/issues/31)) ([f133c21](https://github.com/cwbitz/remnawave-nodes-iac/commit/f133c21a4971dfbb1f43e9cb03c9c8a063aaf1ba))


### Code Refactoring

* **inventory:** adopt the shared host-knob and bootstrap contract ([#32](https://github.com/cwbitz/remnawave-nodes-iac/issues/32)) ([1e6dda9](https://github.com/cwbitz/remnawave-nodes-iac/commit/1e6dda94c8f0b071c5a1af4797bb034871e61fc0))
* **monitoring:** take the Prometheus write endpoint as a base URL ([#33](https://github.com/cwbitz/remnawave-nodes-iac/issues/33)) ([9d0dc8e](https://github.com/cwbitz/remnawave-nodes-iac/commit/9d0dc8e3b093b2a6f8648f45f39239d44b4545a6))

## [3.0.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v2.1.0...v3.0.0) (2026-11-20)


### ⚠ BREAKING CHANGES

* **make:** `make host-init`, `make host-bootstrap`, `make vault-edit`, `make vault-view` and `make hostkey-init` no longer exist; use `make prep`, `make deploy`, `make edit`, `make view` and `make hostkeys`. HOST_IP/HOST_PORT are now IP/PORT, and HOST accepts a comma-separated list of node names.

### Bug Fixes

* **agent:** restart the overlay agent when the daemon is not live ([#30](https://github.com/cwbitz/remnawave-nodes-iac/issues/30)) ([80f20ba](https://github.com/cwbitz/remnawave-nodes-iac/commit/80f20bac958b58ad7057c4d6e6b0b3de3d810907))
* **bootstrap:** report a changed host key as itself, not as bad credentials ([#28](https://github.com/cwbitz/remnawave-nodes-iac/issues/28)) ([5402eef](https://github.com/cwbitz/remnawave-nodes-iac/commit/5402eeff74802954a9e0a43dfffab0aba21112d3))
* **monitoring:** skip the CrowdSec pre-upgrade backup on a fresh host ([#29](https://github.com/cwbitz/remnawave-nodes-iac/issues/29)) ([743bd1a](https://github.com/cwbitz/remnawave-nodes-iac/commit/743bd1a4e0dcdd218875415ee5565165c5abe452))


### Code Refactoring

* **make:** rename the operator targets and accept a HOST list ([#26](https://github.com/cwbitz/remnawave-nodes-iac/issues/26)) ([aef2d41](https://github.com/cwbitz/remnawave-nodes-iac/commit/aef2d4141da8400de9afeb3d2a250848d586e406))

## [2.1.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v2.0.0...v2.1.0) (2026-11-19)


### Features

* **ssh-agent:** gate the insecure key fallback behind AGENT_ALLOW_INSECURE ([#23](https://github.com/cwbitz/remnawave-nodes-iac/issues/23)) ([63d39b3](https://github.com/cwbitz/remnawave-nodes-iac/commit/63d39b3683bd7ef9e9c5674d435770b132baace3))

## [2.0.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v1.2.0...v2.0.0) (2026-11-18)


### ⚠ BREAKING CHANGES

* **monitoring:** monitoring.enabled is no longer an operator knob; drop it from host_vars and toggle the components themselves.
* **inventory:** every host_vars/<host>/main.yml must move its firewall, sshd, monitoring and netbird keys under the matching group, and the NetBird overlay must be enabled explicitly on each node.
* **inventory:** every host_vars/<host>/main.yml must move its flat operator keys under the matching group.

### Code Refactoring

* **inventory:** cascade operator knobs into grouped mappings ([#18](https://github.com/cwbitz/remnawave-nodes-iac/issues/18)) ([b04d875](https://github.com/cwbitz/remnawave-nodes-iac/commit/b04d87588ab99e42d9b2e804adff0de752809d39))
* **inventory:** cascade the service knobs into grouped mappings ([#21](https://github.com/cwbitz/remnawave-nodes-iac/issues/21)) ([9b45c0c](https://github.com/cwbitz/remnawave-nodes-iac/commit/9b45c0ca5cad5c9680e5bbebbdd5314a153f8815))
* **monitoring:** derive the slice toggle from its components ([#22](https://github.com/cwbitz/remnawave-nodes-iac/issues/22)) ([58759ff](https://github.com/cwbitz/remnawave-nodes-iac/commit/58759ffbfd46b69a5af43c5042b54bef9c5b5bc0))

## [1.2.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v1.1.4...v1.2.0) (2026-11-16)


### Features

* **make:** add a rebuilt-host reset switch ([#15](https://github.com/cwbitz/remnawave-nodes-iac/issues/15)) ([b6b5f10](https://github.com/cwbitz/remnawave-nodes-iac/commit/b6b5f10a82a83d56c6b1e196d90da08c1fea2e94))

## [1.1.4](https://github.com/cwbitz/remnawave-nodes-iac/compare/v1.1.3...v1.1.4) (2026-11-16)


### Bug Fixes

* **privacy:** reject a tracked vault backup file ([#12](https://github.com/cwbitz/remnawave-nodes-iac/issues/12)) ([0ea7b66](https://github.com/cwbitz/remnawave-nodes-iac/commit/0ea7b662b8dd12157922eec8ae7785888042ff3e))

## [1.1.3](https://github.com/cwbitz/remnawave-nodes-iac/compare/v1.1.2...v1.1.3) (2026-11-12)


### Bug Fixes

* **ci:** stream the SSH runner output instead of buffering it ([#10](https://github.com/cwbitz/remnawave-nodes-iac/issues/10)) ([db5dd46](https://github.com/cwbitz/remnawave-nodes-iac/commit/db5dd46c1ddf7ae74bb56b4f7f937e0029166a48))

## [1.1.2](https://github.com/cwbitz/remnawave-nodes-iac/compare/v1.1.1...v1.1.2) (2026-11-12)


### Bug Fixes

* **vault:** refuse a vault edit that would drop newly written secrets ([#8](https://github.com/cwbitz/remnawave-nodes-iac/issues/8)) ([4722a22](https://github.com/cwbitz/remnawave-nodes-iac/commit/4722a2257e1f749b8daf9b4a9410954664185a85))

## [1.1.1](https://github.com/cwbitz/remnawave-nodes-iac/compare/v1.1.0...v1.1.1) (2026-10-28)


### Bug Fixes

* **release:** drop the unused component from the release config ([#5](https://github.com/cwbitz/remnawave-nodes-iac/issues/5)) ([a5e0a23](https://github.com/cwbitz/remnawave-nodes-iac/commit/a5e0a23ef4ad4814902095428b3c6f791cdf63ae))

## [1.1.0](https://github.com/cwbitz/remnawave-nodes-iac/compare/v1.0.0...v1.1.0) (2026-10-28)


### Features

* **monitoring:** expose the Alloy scrape cadence ([#3](https://github.com/cwbitz/remnawave-nodes-iac/issues/3)) ([d29172e](https://github.com/cwbitz/remnawave-nodes-iac/commit/d29172e3fb41129bc718bf2c1f7e8c93e4988ab1))

## Changelog

All notable changes to this project are documented here. Releases are cut from
Conventional Commits on `main` by release-please; do not edit this file by hand.
