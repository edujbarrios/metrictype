# Prior art and differentiation

MetricType is not a claim of unprecedented mathematics. This is a preliminary survey, not an exhaustive novelty or trademark search.

| Related approach | Existing scope | MetricType's intended scope |
| --- | --- | --- |
| [Pint](https://pint.readthedocs.io/) / [Astropy units](https://docs.astropy.org/en/stable/units/) / [UCUM](https://ucum.org/) | Physical quantities, units and conversions | Comparability of observations beyond units, including aggregation and declared context |
| [Pandera](https://pandera.readthedocs.io/) | Dataframe schema and value constraints | Relations between independent metric observations |
| [MetricFlow](https://docs.getdbt.com/docs/build/about-metricflow) | Semantic metric definitions and SQL query generation | Local, framework-independent checking of already-computed observations |
| [OpenTelemetry metrics data model](https://opentelemetry.io/docs/specs/otel/metrics/data-model/) | Metric identity, aggregation temporality and stream semantics | Explicit comparison policies across ML, business and engineering |
| [TorchMetrics](https://lightning.ai/docs/torchmetrics/stable/) / [scikit-learn](https://scikit-learn.org/stable/modules/model_evaluation.html) | Computing evaluation metrics | Preserving the meaning of computed values and rejecting unjustified operations |
| [MLflow](https://mlflow.org/docs/latest/) | Experiment and metric tracking | Portable semantic representation independent of tracking infrastructure |
| [Measurement in Science](https://plato.stanford.edu/entries/measurement-science/) | Meaningfulness and scales of measurement | Conservative operational rules in a practical API |

The proposal combines established concepts: measurement scales, context, metric identity, aggregation rules and dimensional conversion. The differentiating hypothesis is that a small, explainable interchange and compatibility layer can be useful between existing tools. It requires real adoption and broader prior-art evaluation before claims of originality are justified.
