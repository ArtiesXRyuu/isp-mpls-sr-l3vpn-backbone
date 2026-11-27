# Known limitations

- PART 02–10 live acceptance remains open. Some integrated network, daemon, or measurement defects may only be observable on a compatible Linux host.
- PE1 and PE2 each remain a single point of failure for their local sites. The backbone can route around a single transit failure, while the F11 dual partition intentionally interrupts intersite traffic.
- Core-router isolation administratively disables both data-plane interfaces. Full container crash and restart qualification remains optional because Containerlab can lose data veth pairs across restart.
- BFD and TI-LFA are disabled. The existing implementation and design documentation preserve them as compatibility-deferred options.
- FRRouting 10.4.1 documents IS-IS SR-MPLS as experimental. The integrated VPNv4 recursion and forwarding path has passed parser and offline checks and awaits live evidence.
- Timing reports express observations at the configured sampling and poll resolution. They cannot establish a hardware SLA or exact values for unobserved transitions.
- Bootstrap is supported for Ubuntu 24.04 amd64. Debian in the managed workspace is used for offline validation only. A different distribution should be qualified separately.
- Acceptance receipts protect integrity against edits made without the owning account's key. They are local to a trusted checkout and operator. A compromised host or operator holding the key is outside this trust model. CI verifies offline and parser layers on hosted runners. Its optional manual runtime job requires separate runner provisioning.
- Dependency advisories remain open where a version change needs approval. The current checks treat the diagram parser as a bounded local/CI tool. Review those pins before extending it to untrusted, interactive rendering or claiming stable readiness. [Audit findings](final-audit.md)
