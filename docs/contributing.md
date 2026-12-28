# For contributors

These pages explain how the project works inside. To set up and use it, start at the
{doc}`overview <index>`.

Read {doc}`architecture` first. The project rules and the commands for the test suite are in
[AGENTS.md](https://github.com/ckeller42/open-california/blob/main/AGENTS.md).

```{toctree}
:maxdepth: 1
:caption: How it works

architecture
BLE protocol <protocol>
Protocol sequences <protocol-sequences>
Frame bit layouts <protocol/frame-layouts>
Signal matrix <protocol/signal-matrix>
UI design rationale <UI-DESIGN-RATIONALE>
```

```{toctree}
:maxdepth: 1
:caption: Code

Python API <api>
ESP32 firmware <firmware>
Firmware C API <firmware-api>
Thermostat algorithm <thermostat-controller>
Cross-language codec <cross-language-codec>
Publish the remote app <remote-app-release>
```

```{toctree}
:maxdepth: 1
:caption: iPhone app (experimental)

ios-app
Development setup <ios-development-setup>
Real-radio checklist <ios-app-radio-checklist>
Siri checklist <ios-app-siri-checklist>
```

```{toctree}
:maxdepth: 1
:caption: Test without a van

simulation-and-testing
Mock camper unit <mock-unit-guide>
App lab <howto-app-lab>
Android phone lab <howto-android-phone-lab>
```

```{toctree}
:maxdepth: 1
:caption: Documentation

traceability
Build the docs <building-the-docs>
```

- {ref}`genindex` — every glossary term and API object.
- [Reverse-engineering notes](https://ckeller42.github.io/open-california/business-logic/index.html) —
  how each protocol fact was established, with captures, decompile citations and dead ends. These
  dated lab notes are **evidence, not product documentation**, so they are published separately
  (also [in the repository](https://github.com/ckeller42/open-california/tree/main/docs/business-logic)).
