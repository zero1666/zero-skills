---
name: model-overview
description: Open, update, or compare Python model architecture overviews using the model-overview renderer, with clickable source locations. Use the latest model code and the previous overview to update the internal graph description without requiring the user to edit JSON.
---

# Model overview

Current scope: model overviews, stage-by-stage comparison, source viewing, and an explicit overview update. Real-time AI drilldown is deferred. Do not start background AI providers, add drilldown controls, or resume the earlier AI acceptance queue.

## Open a model

Find the installed package through `MODEL_OVERVIEW_HOME`, the existing service command, or the skill symlink's real path (`<tool>/skills/model-overview`). Read the package's `README.md` and `python3 -m tool serve --help` for its current command contract.

Reuse the user's reviewed overview and visual style. From the tool directory, start or reuse:

```sh
python3 -m tool serve REPO MODEL --spec OVERVIEW_JSON --port 8769
```

Verify the actual reachable URL. For a remote service, use the available port forwarding. The page loads a graph description and reads repository source; it does not need an AI login. Clicking a model component opens its corresponding current source.

## Update a model overview

When the user asks for an update, the AI coding tool using this skill performs the analysis in this conversation:

1. Read the existing overview, `SCHEMA.md`, the latest model implementation, and relevant configuration or dependencies. Use the previous diagram as a reference to preserve its correct organization and abstraction level. Check changed computation against source; previous descriptions are not authoritative evidence.
2. Update the internal graph description to reflect the changes. Preserve the existing visual language: semantic stages, concurrent tensor streams, typed nodes, and legible layer relationships. Include source evidence for every node. Write a short `logic` paragraph in the user’s language describing what the cited code receives, computes and passes on. Mention the active job configuration when it changes the path. This explanation appears beneath the code. Keep comparisons out of it. Do not write model-specific renderer code or replace the overview with a hand-drawn image.
3. Check actual caller arguments and returns before adding edges. Include shapes and counts only when supported by the code; use symbolic dimensions for runtime-dependent values. Distinguish current configuration from examples in comments. Do not import or execute the model.
4. Validate a candidate description with `python3 -m tool validate CANDIDATE_JSON`. Replace the active description only after validation succeeds. Retain the previous valid version if validation fails.
5. Use the page's **更新总览** control to load the updated description and verify the result. Stop for the user's review at the agreed scope.

JSON is the tool's internal data, maintained by the AI workflow rather than by the user. The page's update control reloads the description; it does not independently understand code or invoke an AI backend. Source changes alone cannot rebuild the architecture. Explain that distinction plainly when reporting an update.

## Compare two models

1. Identify each entry file, branch or source revision, and the role of each job (training, export or inference). Verify the real forward path against the runtime arguments. Label a branch snapshot as such when the exact job commit is unknown.
2. Write a standalone overview for each model. Choose stages by responsibility, e.g. inputs, tokenization, interaction/backbone and scoring. Keep data dependencies within and between stages. For each node, write its own code explanation in `logic` and link the relevant lines.
3. Create a `comparison: 2` description as documented in SCHEMA.md. Align the two graphs by stage in their execution order. Give the comparison a short title and an intro naming its main architectural distinction. Give each stage a short title, a concise keypoint for the overview and a fuller summary for its expanded view. In each comparison, identify what each side receives or computes, then explain what differs for a request, song or score. Avoid inferring quality gains from architecture. A stage that appears on one side may be compared with a null stage on the other.
4. Validate both overviews and the comparison with `python3 -m tool validate FILE.json`. Render an offline report with `python3 -m tool render COMPARE.json -o REPORT.html`. For clickable source use `python3 -m tool serve-compare COMPARE.json --left LEFT_REPO LEFT_MODEL --right RIGHT_REPO RIGHT_MODEL --port PORT`. Check the comparison and representative source links on both sides.

In the stage comparison, use optional `anatomy` to draw the computational distinction readers should see. For example, encode actual concatenated widths in a fusion, or a shrinking history with persistent user and candidate tracks in a pyramid. Trace the loop inputs to determine whether a stream reads the previous or updated state. Fill `conditional` from the current job's flags. Use short labels in the drawing and put the full explanation below the linked source. See SCHEMA.md for the supported forms.

Use both entry names in the comparison title. When the main distinction is where two streams interact, add an `interaction` diagram above the stage comparison. Trace each stream to the first operation in the backbone that consumes both. Show parallel encoders, retained intermediate tensors and repeated reads where they matter. Label the direction of information flow and which state changes. If a side feature interacts earlier, state the scope of the main path in the caption or assessment.

For a structural comparison, include an `assessment` at the end of the overview. Summarize the difference in the path from inputs to prediction, then give one concrete strength and one limitation for each model. Use `assessment.dimensions` for a side-by-side comparison of candidate representation, the source of attention Q/K/V, readout and supervision where relevant. Distinguish token counts from embedding widths and follow any retained intermediate states through the caller. Ground each point in a module, dependency or tensor and link relevant node IDs. Identify the active inference path when training adds other branches. Tie claims about quality, latency or memory to comparable measurements.

## Inspect recent offline metrics when requested

Use the configured training platform or a user-supplied evaluation export. For Venus, first identify the job role, run and model version. Read recorded evaluation metrics from the run’s TensorBoard events, evaluation output or logs. For an inference job, trace the training job via the model artifact before attributing training metrics to it.

Report the evaluation period, data partition or step, exact task and domain, metric tag, and source. Distinguish training-window metrics from held-out evaluation. Compare AUC/GAUC changes across checkpoints only for a common task, population and aggregation definition. If sample counts, GAUC grouping or baseline are unknown, label them accordingly. Do not derive GAUC from aggregate AUC. When no measured values are available, report what was checked instead of filling in a curve.

For dated observations, save a metrics JSON file next to the comparison and set its optional `metrics` filename. Follow SCHEMA.md. Use separate runs for different jobs or phases. Give each model a short `label` for the legend. Keep the original `task` tag and use the loss or metric registration code to identify its `target` and optional `head`. Curves from different models share a scene and target when they predict the same outcome for the selected scene. For a model with multiple heads, preserve each head as a separate curve and list the preferred head first. For a standalone model, use its label alone. An unmapped task defaults to its raw task name.

For each run, record the sample window and observation dates. Include the loaded checkpoint version and originating training run when the selected job runs inference. Filter zero-sample placeholders, keep missing measurements absent, and retain sample counts. Verify the legend, selector and point values against the original logs. A shared target makes curves easier to inspect. Computing a cross-model difference additionally requires aligned sample populations, window and evaluation definition.

To extend a window, anchor it to each model's latest completed sample day, or to the saved checkpoint being compared. Read full training logs and follow a resumed run across sessions only when the saved and restored checkpoint IDs match and the metric definition is consistent. Preserve the session and log source in the measurement export. Report the number of observed days within the requested calendar window and the dates of any gaps. The period selector filters the observations included in the report.
