# What the agent layer reads from a perception run

4 December 2026. For the perception side and the agent layer.

The two halves share files only. The perception chain writes one folder per camera, `perception_runs/<run>/<camera>/`, and the agent layer reads it through one adapter (`cctv_playground/perception.py`). This page lists every field that adapter reads. A field that is not listed here is not read, so it can change freely.

## Check a folder

```
python scripts/check_perception_run.py perception_runs/dev-01
python scripts/check_perception_run.py perception_runs/dev-01 --index site_real/index.json   # folder names too
python scripts/check_perception_run.py --fields                                             # print the table below
```

- It is free: no model call, no video, no image.
- It prints one line per camera, then every problem in plain words.
- The exit code is 0 when the folder passes and 1 when it does not.
- It passes on `perception_runs/dev-01` and on the test fixtures.

## The files

| File | Needed | What it is |
|---|---|---|
| `incidents.json` | always | The alerts, in the alert format version 3: a list, one item per alert, in its final state. |
| `run.json` | optional | What was run. Two fields are read. |
| `status.json` | optional | The camera's status. Only its object hints are read. |
| `calls.json` | when `status.json` holds an object hint | The prepared calls. Only the calls of object hints are read. It is a list, or an object with a `calls` list. |
| images | optional | At the path each alert names in `board.path`, relative to the camera folder. They are not in git, and the check does not look for them. |

The name of each camera folder must be a camera id of the site.

## The fields

How to read a field:

- `a.b` is the field `b` inside the object `a`.
- `a[]` is every item of the list `a`.
- `a[kind=label]` is only the items of `a` whose `kind` is `label`.
- "always" means the adapter stops or loses the item without it. "optional" means the field may be missing or empty.
- Every time is in microseconds of video from frame 0. Site time is `origin` plus that time.

| File | Field | Type | Needed | Used for |
|---|---|---|---|---|
| `incidents.json` | `id` | text | always | The alert's id. The candidate id is `<camera>-<id>`, and the run log repeats it in `perception_alert_ids`. |
| `incidents.json` | `cls` | text | always | The class: `person_down`, `fight`, `object_left` or `intrusion`. It gives the kind and the route. |
| `incidents.json` | `clock.incident_us` | whole number | always | When the alert exists in the registry. No candidate is released before it. |
| `incidents.json` | `evidence` | list | always | The 10-second pieces of the alert. |
| `incidents.json` | `evidence[].clock.incident_us` | whole number | always | When the piece is known. A later piece is an update or a follow-up. |
| `incidents.json` | `evidence[].start_us` | whole number | always | Start of the piece: first seen, and the span used for scoring. |
| `incidents.json` | `evidence[].end_us` | whole number | always | End of the piece. |
| `incidents.json` | `evidence[].key` | text | optional | Ties the piece to the answer of the same call, so the answer is known with the piece. |
| `incidents.json` | `evidence[].window` | whole number | optional | Ties a follow-up piece to the answer about it. |
| `incidents.json` | `answers` | list | always | The model's answers. The list may be empty. |
| `incidents.json` | `answers[].key` | text | optional | See `evidence[].key`. |
| `incidents.json` | `answers[].response_us` | whole number | optional | When the answer arrived. Needed unless a piece shares the answer's key. |
| `incidents.json` | `answers[].verdict` | text | optional | The model's verdict, shown to the agent. |
| `incidents.json` | `answers[].region` | text | optional | The zoom the answer is about (Z1 to Z3, or V), in an update. |
| `incidents.json` | `answers[].reason` | text | optional | The sentence about the event. Gender words are replaced before anyone reads it. |
| `incidents.json` | `answers[].summary` | text | optional | The summary of the scene. |
| `incidents.json` | `answers[].window` | whole number | optional | See `evidence[].window`. |
| `incidents.json` | `notifications` | list | optional | What the chain announced about the alert. |
| `incidents.json` | `notifications[].kind` | text | optional | Only the items of kind `label` are read. |
| `incidents.json` | `notifications[kind=label].at_us` | whole number | always | When the person check was known. A closed-zone alert waits up to 15 s for the first one. |
| `incidents.json` | `notifications[kind=label].label` | text | always | The person check: `confirmed`, `not_confirmed` or `unverified`. |
| `incidents.json` | `board.path` | text | optional | The alert's image, relative to the camera folder. |
| `incidents.json` | `board.zoom` | text | optional | The zoom of that image. |
| `incidents.json` | `anchor_box_px` | four numbers | optional | Where the alert is in the frame. Used to link two alerts of one event. |
| `incidents.json` | `frame_size` | two whole numbers | optional | Width and height of the frame. |
| `incidents.json` | `full_frame` | true or false | optional | Whether the alert is about the whole scene. |
| `run.json` | `origin` | date and time | optional | The clock time of video second 0. Without it the camera's start in the site index is used. |
| `run.json` | `cost_usd` | number | optional | The perception cost of this camera, for the run's total. |
| `status.json` | `secondary` | list | optional | Sightings outside the chain's alert rules. |
| `status.json` | `secondary[].kind` | text | optional | Only the items of kind `object_hint` are read. |
| `status.json` | `secondary[kind=object_hint].key` | text | always | Finds the hint's call in `calls.json`. The run log repeats it in `perception_hint_keys`. |
| `status.json` | `secondary[kind=object_hint].t_us` | whole number | always | When the hint is known. |
| `status.json` | `secondary[kind=object_hint].verdict` | text | optional | The model's verdict. |
| `status.json` | `secondary[kind=object_hint].region` | text | optional | The zoom, or V for the whole scene. |
| `status.json` | `secondary[kind=object_hint].reason` | text | optional | The sentence about the object. |
| `status.json` | `secondary[kind=object_hint].summary` | text | optional | The summary of the scene. |
| `status.json` | `secondary[kind=object_hint].board.path` | text | optional | The hint's image, relative to the camera folder. |
| `status.json` | `secondary[kind=object_hint].window` | whole number | optional | Names the hint card. Without it the piece's start is used. |
| `calls.json` | `calls[].key` | text | always | The call of a hint has the hint's key. |
| `calls.json` | `calls[].start_us` | whole number | always | Start of the hint's piece. A hint holds no span of its own. |
| `calls.json` | `calls[].end_us` | whole number | always | End of the hint's piece. The hint is released 30 s later. |
| `calls.json` | `calls[].frame_size` | two whole numbers | optional | Width and height of the frame. |

## Rules the check adds

- An answer must have a time: its own `response_us`, or a piece with the same `key`. An answer with neither is never shown.
- Each object hint must have a call with the same `key` in `calls.json`. A hint holds no span of its own, so without its call it cannot be timed.

## What the run log gives back

Each card and follow-up row of `run_log.jsonl` carries the ids and times needed to join it with the perception registry:

| Run-log field | Joins with |
|---|---|
| `perception_alert_ids` | `id` in `incidents.json`, as written |
| `perception_hint_keys` | `key` of an object hint in `status.json` (a hint card has no alert id) |
| `perception_time_us` | the time the candidate was released, in video microseconds |
| `guard_visible_us` | the time the guard could see it, in video microseconds; empty when it was not shown |
| `shown[].at_us`, `shown[].visible_us` | the same two times for each release, attached alert, update and follow-up of the card |
| `shown[].spans_us` | `start_us` and `end_us` of the pieces shown |

The wall-clock fields next to them (`perception_time`, `guard_visible`, `shown[].at`, ...) are cut to the second. The microsecond fields are exact.

## Where the list lives

The list is in code, in `cctv_playground/perception_fields.py`. This page repeats it, and a test fails when the two differ. To change what the adapter reads, change the code, the list and this page together.
