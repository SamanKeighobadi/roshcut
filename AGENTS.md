# RoshCut repository guidance

- Read [the architecture](docs/architecture.md) and [contribution guide](CONTRIBUTING.md) before changing behavior. Keep English documentation, diagrams, decisions, examples and roadmap status current in the same change as the code.
- Update the English [phase journal](docs/phases.md) with every milestone. Explain the problem, architecture change, reproducible evidence, manual decisions and remaining limits.
- Document consequential decisions under [docs/decisions](docs/decisions/README.md). Keep proposals distinct from shipped behavior. Explain where data crosses a process or provider boundary.
- Keep the local editing path independent of provider credentials. Use synthetic fixtures in the repository. Never commit user recordings, private transcripts or credentials.
- Follow the contract regeneration and test steps in CONTRIBUTING.md. Write comments and commit messages in English.
