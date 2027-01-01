# Changelog

## [1.16.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.15.0...v1.16.0) (2027-01-01)


### Features

* **switch:** add per-zone boost and time left ([912d668](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/912d668efda406e3cc23b61ac5b6084867e720dc))

## [1.15.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.14.0...v1.15.0) (2026-12-26)


### Features

* **number:** use and expose seasonal comfort limits ([4520023](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/4520023c1837768bbf278cfdeed05ae70b6b8c40))

## [1.14.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.13.2...v1.14.0) (2026-12-22)


### Features

* **climate:** show a zone idle when its outlet is closed ([84a1d75](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/84a1d754936a5e67f7beb06f9f22fedf3c2d0227))

## [1.13.2](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.13.1...v1.13.2) (2026-12-21)


### Bug Fixes

* **core:** look devices up with the non-deprecated registry API ([38ed3ce](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/38ed3ce59f417cde9b2f98003ccf964338a417d6))

## [1.13.1](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.13.0...v1.13.1) (2026-12-20)


### Bug Fixes

* **sensor:** read hub uptime past one day ([29a1409](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/29a14098189a71974ee204ed894ee0e6a1146cb9))

## [1.13.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.12.0...v1.13.0) (2026-12-18)


### Features

* **mqtt:** send HVAC commands on reGATE 4.1 ([1f033b3](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/1f033b33fb66fc5f28de0d8ca57772bd9b9f38f5))
* **repairs:** warn when zones are listed but no climate data is understood ([14f13b0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/14f13b045752a0398d93cdd781c718dd2bab2a75))
* **sensor:** match each zone's outlets against its own unit ([871b839](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/871b83908354ea62f19c4f5ee8c5cdfb6124e282))


### Bug Fixes

* **diagnostics:** redact zone names in the zone mappings ([8dec393](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/8dec3934f2172093cdc22fb591daf70e0098ca92))
* **mqtt:** follow the reGATE 4.1 device topic layout ([757a9a2](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/757a9a27c0d7c2cce606acc513e0c288c888eab7))
* **mqtt:** support both hub layouts side by side ([ecbe6a1](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/ecbe6a1ad57d9c18daf11c10f313266ed2275a07))
* **zigbee:** reach thermostats on hub 4.1 ([65801e6](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/65801e69344b2f9eac45a0afa0fffe56f25360fd))

## [1.12.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.11.0...v1.12.0) (2026-12-15)


### Features

* **sensor:** expose each zone's temperature ([e35ba2d](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/e35ba2de0c571264805e7e31693b19e002985526))


### Bug Fixes

* **climate:** provide the native_ temperature members ([c16546f](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/c16546f289aa0aeb8fa5595d4f85564379498a3f))
* **entity:** build DeviceInfo through its constructor ([b7a4dfd](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/b7a4dfda46ce2ccf0215389cb1a30584447f98f2))
* **entity:** link devices to the hub by registry id ([5542df4](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/5542df48b665efc2e66168ff32da5e0fe81f74a4))

## [1.11.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.10.2...v1.11.0) (2026-12-14)


### Features

* **repair:** recalibrate offline thermostat from issue ([53a62b9](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/53a62b9d1727eae03e88df20181c966d83e2757e))

## [1.10.2](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.10.1...v1.10.2) (2026-12-14)


### Bug Fixes

* **health:** count best progress in stall check ([809d989](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/809d9895036e65f3b73a6c483c13356c1e0a8db4))
* **sensor:** use UnitOfDensity for µg/m³ air quality units ([a1dba4e](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/a1dba4e67a4d1bef53177c72d979c0b88ab5e2ec))
* **telemetry:** treat Bloc CVC Z_* zone regulation keys as known ([11294f8](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/11294f80e4655be152dff470683320bc93fb6718))

## [1.10.1](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.10.0...v1.10.1) (2026-12-10)


### Bug Fixes

* **climate:** read heat/cool from mode, not PAC ([f6ea1bc](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/f6ea1bc15c2f0e30897f8d8e40d580c1cd3f9c7e))
* **config:** follow hub IP changes on DHCP discovery ([b595224](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/b595224b08032ff938688f9c448ebeace9ceaef3))

## [1.10.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.9.0...v1.10.0) (2026-12-09)


### Features

* **sensor:** show whether each zone is being blown into ([ca11b24](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/ca11b24579c70a829f917161cc0deaebb52e8276))

## [1.9.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.8.0...v1.9.0) (2026-12-07)


### Features

* **switch:** add per-zone thermostat override ([d399659](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/d399659698104ba49e3088e51fc018018a75d8aa))

## [1.8.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.7.0...v1.8.0) (2026-12-06)


### Features

* **button:** calibrate a reSENS thermostat per zone ([d98883e](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/d98883e6277eef3734fe8c8413d0bfe66c40399e))
* **button:** reboot a reSENS thermostat per zone ([39441d5](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/39441d5b08a79f2a963b436a9533d0f293c66274))
* **sensor:** expose all 38 hub vitals ([dee1187](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/dee11871752830d04948b52007dcc0dac2e76b9a))
* **sensor:** expose outdoor conditions and air quality ([c096cd0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/c096cd05e52f225b12c4390cf25a87cd7cc2be74))
* **sensor:** read the hub's own sensor board ([02fb149](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/02fb1490d52c815c72e6d375852b7e893067652f))
* **sensor:** read what a reSENS says about itself ([519910c](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/519910cc6a9291ee3b7714bd0a2f13361b53cefc))


### Bug Fixes

* **devices:** clear the identity Bloc CVC no longer owns ([133f142](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/133f1420fc439570b381ec16fbd1fbfe3af73b0f))
* **translations:** carry the renames into strings.json ([727fe8c](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/727fe8cf697c87f5843e8a532585840e4b886c66))

## [1.7.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.6.0...v1.7.0) (2026-12-06)


### Features

* **climate:** report whether a zone is being heated ([0764106](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/076410660bd089c43e38155d67dce4b3d1788422))


### Bug Fixes

* **fan:** treat a zero purifier slider as off ([be21431](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/be21431f1eaea3a173be4eacd526eaa6e69bbe4e))
* **number:** give the temperature offset its own range ([73896bd](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/73896bd631463aa13402c5a5196662c1e8c2c863))
* **number:** read scheduler Day and Night from their hour ([1eb85f4](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/1eb85f4fd155aefea1d4122ea31ac3b7108f9207))
* **number:** widen the scheduler water setpoint range ([acb32c7](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/acb32c77dffe4b5d233d6926b09715fdceaee0cd))
* **repairs:** round the stall thresholds to 3 decimals ([aa58851](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/aa588516b93a934b66da555904aa80134518b691))
* **repairs:** run the stall clock only when a gap remains ([8d03dd9](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/8d03dd9cd2fde27753b4cc730336d13716f617e7))
* **sensor:** publish window and detection delays in ms ([c5d3f16](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/c5d3f16ba44f75e6214061676e1601b48b6e9ad3))
* **sensor:** read terminal enum fields as text ([53c10a4](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/53c10a4c62230905ce6c9693a96cba3f757a8b51))
* **sensor:** render operating authorization as a boolean ([e676e46](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/e676e46f46be255d362d98d90694129e01dcf1de))

## [1.6.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.5.2...v1.6.0) (2026-12-06)


### Features

* **diagnostics:** hub vitals and global alarm ([1156426](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/1156426b30a074d68e02395fe63e30b24399143d))
* **diagnostics:** thermostat health, log and mesh ([972c976](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/972c976019f748623b232e9cb8e9b3f10fef45ea))

## [1.5.2](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.5.1...v1.5.2) (2026-11-13)


### Bug Fixes

* **platforms:** tolerate dispatcher payload in dynamic refresh ([dadecec](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/dadecec93535ab2f72245036d9bab67b65f74742))

## [1.5.1](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.5.0...v1.5.1) (2026-10-21)


### Features

* **diagnostics:** expose cooling capability and heat/cool state ([22cfa8d](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/22cfa8db1eb2683bf5bbbef950701b480094674e))

## [1.5.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.4.2...v1.5.0) (2026-10-21)


### Features

* **discovery:** auto-detect reGATE hub via DHCP hostname ([f53b6ba](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/f53b6baf8fd2b289b45a5782fc9f9ed26fe96918))
* **mqtt:** support optional broker username/password ([51742ae](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/51742ae72dd1388d0a57b7b8204a72a70c483896))
* show hub firmware and serial on device page ([b4158cc](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/b4158cc6ad3e3be1c6acca4019693d2274d09d39))


### Bug Fixes

* **climate:** derive heat/cool from system PAC, not room temperature ([3e673b9](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/3e673b9ef00dea3a05fb952db7b84efa284b928e))

## [1.4.2](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.4.1...v1.4.2) (2026-10-19)


### Bug Fixes

* **exceptions:** translate MqttNotConnected message ([76d1e01](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/76d1e01e5dba21c8cd19986eea898dfb32d68946))

## [1.4.1](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.4.0...v1.4.1) (2026-08-31)


### Bug Fixes

* repair runtime_data regressions from the store refactor ([c673223](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/c67322322583524995372d6b133dd6b9525f4f1d))

## [1.4.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.3.0...v1.4.0) (2026-08-28)


### Features

* reload on options change, zone availability, i18n parity test ([a649349](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/a649349c20b7a22abd508bc67af702e2b8c2c798))
* telemetry github-label source of truth, sync tooling, migration scaffold ([e211419](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/e2114191ab5a1553a683750829a6e131e15ff596))


### Bug Fixes

* address HACS review feedback ([10ba1e9](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/10ba1e9a07202da58f18312c195faab08eb06484))

## [1.3.0](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/compare/v1.2.4...v1.3.0) (2026-08-12)


### Features

* **config:** add reconfigure flow to edit host/port/prefix ([f22db5b](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/commit/f22db5b8e2541c297ec4383b0009520333348ef2))
