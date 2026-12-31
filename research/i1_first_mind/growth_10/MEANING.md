# GNLE-08 | Lane 02: what an individual can learn from a pointing demonstration

**Status:** pre-activity candidate for primary v8.5 Stage B. This describes an implementation and its limits, not a capability verdict. Growth-09 native physical effects are not changed here. No new language model, learned geometry, global dictionary, reward model or native target channel.

## Input and source of truth

Each owner has its own `gnle8::Meaning` with two independent opaque symbols and four append-only teaching opportunities. The identity of either symbol says nothing about the other. No symbol is interpreted by numeric magnitude, spelling, global lookup or by assuming opposite meanings. A held or novel query is read-only.

At cue time the actor supplies the already observed locations of both public object IDs (1 and 2) and of the addressed public reference station, plus the actor's then-current pose. Relative grid coordinates originate at this episode's birth; world x increases eastward and y southward. Object/target locations from a seed, global layout, native task, scorer or teacher-private assignment are not acceptable. A missing sight is a separate flag: a legitimate observed zero coordinate is not missing. The actor receives neither an oracle answer nor the native task's preferred object.

Each teaching record separates (1) the teacher's public word and pointed object ID, (2) the actor's own prior observations, and (3) the first actual observed front-object to own-hand transfer, if any. Caller reads the first genuine native Pick's before/after effect, not just its action/receipt acceptance. The caller must retain its linked raw cue, observations, action and receipt; a boolean alone is not external evidence. Physical transfer independently grounds *which object the actor picked*; it does **not** prove a teacher's convention, sincerity, task success or a word's universal meaning. An unseen or equal-reference-distance scene, missing point, wrong pickup or failed transfer consumes the attempt and preserves the old mask. A retry cannot replace it. The learner has no teacher or navigation interface.

## Representation and abstention

At the outset every symbol has the same six possible conventions, mask `0b111111` (63), and no confirmed record. Bit order is fixed:

| Bit | Hypothesis | Choice within the two observed objects |
|---|---|---|
| 0/1 | Near/far reference | Smaller/larger Manhattan distance to the addressed station |
| 2/3 | Fixed ID | 1 / 2 |
| 4/5 | Body-left/right | Smaller/larger projection onto the right axis of the actor **at the cue** |

With displacement `(dx,dy)` from the cue pose, right-axis projection for heading N/E/S/W is respectively `dx,dy,-dx,-dy`. Left is the *more left of these two*, not necessarily on the actor's left half-plane. Equal projections or equal Manhattan distances have no unique referent **for that relation**. Geometry and this hypothesis vocabulary are engineered priors, not learned physics.

An attested transfer confirms a teaching observation only when the prior scene is complete and has unequal reference distances, the point is 1 or 2, and the first actual pickup equals the point. From the current mask remove only candidates whose definite choice disagrees with that point. An equal-reference-distance training record, even if the teacher points and the agent picks the pointed object, is archived unconfirmed and does not narrow *any* candidate. Within an eligible demonstration, a laterally tied candidate is uninformative and remains possible; missing observations do not supply even partial labels. A new record never erases or rewrites old evidence. A later incompatible confirmed demonstration can empty the mask. Empty remains contradiction; there is no silent reset or new guessed convention. `mask` alone is not a prediction: unseen also reports 63.

A held choice requires a confirmed record for **this** symbol, complete sightings and a unique object on which *all* remaining candidates agree. A tied candidate, disagreement or empty mask means UNKNOWN (ID 0) and permits no guessed Pick. Additionally the common protocol excludes all equal-reference-distance cases from definite choices regardless of mask, for every arm. Passing this tie guard is thus not evidence that an individual discovered how to measure uncertainty. Incomplete geometry, a new token, a contradiction and public equal distance should be separately recognizable from the raw record; none are relabeled as a successful unique choice.

## Same-information comparisons

- **B0** ignores the word and selection history; proposes fixed public ID 1 on a complete non-tied scene. It cannot know that a symbol is novel.
- **B1** fits one fixed shortcut for each symbol from its confirmed teaching records only: ID 1, ID 2, more left, more right, nearer birth origin, farther birth origin, in that frozen order. Rank by number of training hits; break equal scores by that order. If the chosen geometric shortcut ties on the current scene, abstain. No test-label lookahead or tuning.
- **B2** repeats this symbol's most recent *confirmed* teacher point without learning a spatial relation. Unknown if none.
- **B3 = B4 (merged before freeze).** Directly intersecting all six candidate sets from the same admissible record list (B3) equals the owner's stored incremental mask (B4): initial sets match, an unconfirmed receipt leaves both unchanged, and each confirmed receipt removes the same definite disagreements. Intersection is associative; the readout and guards are identical. These are one method and one physical execution, **not** two independent wins. The independent auditor should recompute the mask from public cue/pick histories (not the learner's exported mask), choose from held own scenes and check against actual commitments. A tie to direct inference is expected and is not an advantage.

All arms have the same observational authority. Predictive IDs are distinct from native first pickup, energy use and actual task outcome. No own state changes after teaching; held pairs share the same frozen owner and receive fresh identical physical starts. The parent's exposure, physical action and denominator rules govern reporting; this module may abstain, never exclude cases.

## Boundary and accounting

`meaning.hpp/.cpp` implement fixed arrays, no dynamic learner allocation; `private_bytes()` reports the complete fixed C++ object including unused capacity and padding. The build asserts the owner's lexical state stays within 4 KiB. Public event trails, native navigator/map, evaluator and physical-world state are separate; the total resource report must not treat this one count as all actor memory. `fingerprint()` folds explicit canonical field values, not raw padding; it is a diagnostic for unchanged state, not a security or proof primitive. Exact evidence can be compared directly via `record(i)`.

No persistence/file format, vocabulary beyond the two words, learned syntax, spontaneous communication, cultural formation, general semantic understanding, adaptation after the frozen training period or consciousness follows from this implementation. No native compile/run or teacher/data access was performed by the lane-02 author. Stage disposition belongs to the independent raw audit and the primary reviewer.
