# Correlation versus intervention (generated from experiment outputs)

Association = observed telemetry of factual runs. Effect = paired do() contrast in the synthetic model (total effect, latent values), per unit of the source, sustained from step 360 to 720.

| Source -> target | Pearson | Spearman | OLS slope | Sustained effect per unit [95% CI] | Interpretation |
|---|---:|---:|---:|---|---|
| coolant_command -> outlet_temperature | +0.595 | +0.982 | 47.71 | -22.35 [-23.09, -21.61] | observational Spearman +0.98, but the interventional response has the OPPOSITE sign: correlation does not estimate the causal effect here |
| outlet_temperature -> coolant_command | +0.595 | +0.982 | 0.007416 | 0.0348 [0.03325, 0.03635] | observational Spearman +0.98; interventional response has the same sign (total effect, not necessarily a direct edge) |
| vibration -> bearing_temperature | +0.690 | +0.714 | 4.651 | 0 [0, 0] | observational Spearman +0.71, but the paired intervention changed the target by exactly 0 in every episode: the association is not produced by this direction of influence (common causes or reverse direction) |
| bearing_temperature -> vibration | +0.690 | +0.714 | 0.1025 | 0 [0, 0] | observational Spearman +0.71, but the paired intervention changed the target by exactly 0 in every episode: the association is not produced by this direction of influence (common causes or reverse direction) |
| motor_current -> vibration | +0.258 | +0.652 | 0.02556 | 0 [0, 0] | observational Spearman +0.65, but the paired intervention changed the target by exactly 0 in every episode: the association is not produced by this direction of influence (common causes or reverse direction) |
| vibration -> motor_current | +0.258 | +0.652 | 2.609 | 0 [0, 0] | observational Spearman +0.65, but the paired intervention changed the target by exactly 0 in every episode: the association is not produced by this direction of influence (common causes or reverse direction) |
| bearing_wear -> vibration | +0.911 | +0.494 | 7.074 | 3.105 [2.576, 3.634] | observational Spearman +0.49; interventional response has the same sign (total effect, not necessarily a direct edge) |
| vibration -> bearing_wear | +0.911 | +0.494 | 0.1174 | 0 [0, 0] | observational Spearman +0.49, but the paired intervention changed the target by exactly 0 in every episode: the association is not produced by this direction of influence (common causes or reverse direction) |
| operating_load -> heat_generation | +0.994 | +0.986 | 58.82 | 55.27 [54.57, 55.98] | observational Spearman +0.99; interventional response has the same sign (total effect, not necessarily a direct edge) |
| heat_generation -> operating_load | +0.994 | +0.986 | 0.0168 | 0 [0, 0] | observational Spearman +0.99, but the paired intervention changed the target by exactly 0 in every episode: the association is not produced by this direction of influence (common causes or reverse direction) |
