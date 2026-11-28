# Writing a detector

```python
from membra import Guard, Stage
from membra.detectors import Detector

class NoProjectCodenames(Detector):
    name = "codenames"
    stages = frozenset({Stage.INPUT, Stage.OUTPUT})

    def scan(self, ctx):
        start = ctx.text.find("Project Bluebird")
        if start >= 0:
            yield self.finding("secret", "codenames.bluebird", "Internal codename", 0.9,
                               span=(start, start + 16), replacement="[REDACTED:codename]")

guard = Guard(extra_detectors=[NoProjectCodenames()])
```

Ship it as a package:

```toml
[project.entry-points."membra.detectors"]
codenames = "your_package:NoProjectCodenames"
```

Installed plugins run in every `Guard`, including hooks and the gateway. Install only plugins
you trust: they see all content.

## Contributing a built-in rule

1. Add a `Rule` with a unique `area.name` id; bound every repetition (`{0,80}`, not `.*`).
2. Add tests for one attack **and** the harmless look-alike you were most worried about.
3. Run `pytest` and `python benchmarks/run.py`; include both numbers in the PR.
4. Do not tune rules to the benchmark sentences; add new corpus lines in a separate commit.
