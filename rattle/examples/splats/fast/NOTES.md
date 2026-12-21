# fast: notes

`fast::render` states the contract that `plain::render` states, the spec's strict rules, with a
tolerance of 1/1000 instead of 1/1000000: `result ∈ picture (strict (1 ÷ 1000))`. The capped mode
has its own entry point, `fast::render_capped`, which states only `picture (standard (1 ÷ 1000))`,
since a skip at q ≥ 9 is a standard rule and not a strict one. `fast` is built with
`proved = False`. Of its proof only the threads (`threads.rt`) are done; the Proof section below
maps what is left. This file holds five things:

- why the default mode keeps to each strict rule, and the capped mode to the standard ones;
- the error budget that the tolerance has to cover;
- the facts that a proof will need, which the code's comments cite as `FACT name`;
- the log of experiments, with timings;
- the state of the proof (Proof, below).

## The pipeline

Each splat's region is where α ≥ 1/255, which is q < 2 ln(255 o). By default `fast` draws
all of it, as the reference's per-pixel test does. With `Frame::capped` (`SPLAT_CAP=1` in the
demo, `render_capped` in the library), it stops the region at q = 9 as well, which only the
spec's standard rules allow. That mode is at most 7% faster, and no faster on bicycle and
knock, and further from the reference (see the gate below).

| stage | what it does | threads |
|---|---|---|
| project | Takes the scene in chunks of 2048 Gaussians, dealt to the threads in turn (chunk j to thread j mod n). The geometry is f64, 4 Gaussians at a time in f64x4 lanes, and so is the SH basis at the 4 view directions; each lane's colour is then summed in scalar f64 FMA, in two halves. Each visible splat gets a 64-byte `Splat` (which holds ln(o)/8 as its `fade` instead of the opacity) for the rasterizer, a 16-byte `Place` for binning, and a u64 key: the f32 bits of its depth, above its slot. Where a splat's box of tiles is more than one tile wide and more than one high, `project` also works out the exact columns of tiles that its region meets in each row of tiles. | static, chunks dealt in turn |
| sort | A stable LSD radix sort of the keys: passes of up to 12 bits, over only the bits in which the keys differ. It then gathers the `Place`s into depth order. | static; each (digit, thread) writes its own run of the output; 1 thread below 100k splats |
| bin | `project` already counted, per thread, the splats that meet each tile. Bin sums those counts into the start of each tile's list, splits the rows of tiles into one band per thread with about as many pairs each, and each thread goes through all the places in depth order, writing the ids of those that meet its band. | static bands |
| raster | Each thread draws whole rows of tiles, dealt out by their pairs (below). A tile is 16 pixels across and 64 down, held as 128 f32x8 vectors (two a row) of light left and colour, 16 KB in L1. The splats of a tile's list are copied in 128 at a time. A splat is set up for 8 rows at a time from its top row in the tile; for each of the two columns of vectors a u64 has a bit per row, for the rows it reaches and for the rows not yet stopped. Every 32 splats the tile looks for vectors that may stop, among those drawn since it last looked. | static, balanced by pairs |

Threads are scoped: `threads::each` splits the parts with `split_at_mut` and runs them with
`std::thread::join`, so each stage starts its threads and joins them. Before a stage, the caller
splits each buffer it writes into disjoint `&mut` parts, one per thread (`threads::take`); no
memory is shared but by `&`, and nothing in `fast` is `unsafe`. Until round four the threads came
from a persistent pool, claimed chunks and tiles through an atomic counter, and wrote through a raw
pointer (`threads::Shared`); the prover has no rule for that (see Proof).

## The rules

`picture` takes a set of rules (`model/specs/Picture.antt`). Under `strict` a splat is left out of
a pixel only by the test on α, two depths are out of order only by a relative 2⁻²² (`tie`), a
pixel may halt only before a splat, where the light still to come is below 1/10000 + ε (the
background then gets it), and α is capped at exactly 0.99. `standard` also allows a skip where
q ≥ 9 − ε, depths out of order by an absolute ε, a cut at the splat that would leave less than
1/10000 + ε (dropping that splat too), and caps up to 0.999; it has no halt.

The default mode (`render`) keeps each strict rule:

- **q-region (no skip by q).** The region is q < reach with reach = 2 ln(255 o), not capped at 9
  (`project_all` caps only when `view.capped`; so does the scalar `project`). Everything that
  leaves a splat out of a pixel is an α test or within one of it: o ≤ 1/255 (α ≤ o), the lane
  test q < reach in f32 (q within a relative 10⁻⁶ of reach there, so α within 10⁻⁸ of 1/255),
  the rows from hy and the vector masks (FACT vectors) and the tile lists with a 0.001 px margin
  (FACT bins), all of which can only drop a lane at q ≈ reach. So no pixel with α ≥ 1/255 + ε is
  left out (FACT q-region).
- **order (tie).** Keys are the f32 bits of the f64 depth, sorted stably (FACT order). Two splats
  drawn out of their exact order have equal f32 keys, or f64 depths within their rounding. Equal
  keys put both f64 depths in one f32 rounding interval, so d₁ ≤ d₂ (1 + 2⁻²⁴)/(1 − 2⁻²⁴), about
  d₂ (1 + 2⁻²³). The f64 depth is within 5·10⁻¹² of the exact one (the bound on m in FACT
  direction), a relative 2.5·10⁻¹¹ at a depth above 0.2. So d₁ ≤ d₂ (1 + 2⁻²³ + 10⁻¹⁰), inside
  2⁻²². No absolute slack is used. The near plane is mz > 0.2 in f64, within 10⁻¹² of it.
- **halt.** The tile forgets a vector only when no lane has `left ≥ STOP`, with STOP the f32 of
  10⁻⁴, which is 9.99999975·10⁻⁵, below 10⁻⁴. The test is on the light carried to the next splat,
  T, not on T·(1 − α) of a splat to come; and the vector is then drawn no more, so the pixel
  halts before the next splat that would cover it, and `develop` gives the background that T
  (FACT stop). The carried f32 `left` is within a relative n·u ≈ 1.4·10⁻⁴ of the product of the
  (1 − a) of the shares a ∈ near ε α that the budget below chooses, plus at most n·2⁻¹⁴⁹ where it
  is subnormal; so the spec's T is below 10⁻⁴ (1 + 1.5·10⁻⁴) < 10⁻⁴ + ε, as `halt` asks. A pixel
  whose vector is still live draws on, which strict allows (it never has to halt). Nothing uses
  `cut`.
- **cap.** `CEILING` is the f32 of 0.99, 0.99000001; α = min(P(y)⁸, CEILING) is within 10⁻⁸ of
  the strict cap's min(o e^{−q/2}, 0.99), inside the α budget.

The capped mode (`render_capped`, or `Frame::capped`) keeps the standard rules instead: its skip
at q = 9 is `far` (q ≥ 9 − ε), its order is within an absolute 2⁻¹⁰ < ε (depths are below about
11197 under Tame, where the f32 step is at most 2⁻¹⁰), its cap is 0.99 (in standard's
[0.99, 0.999]), and its lazy stop, which standard has no halt for, is standard's `cut`: where the
tile forgets a vector, T < 10⁻⁴, so the next splat that would cover the pixel leaves it
T(1 − α) < 10⁻⁴ + ε, and the pixel may stop there with the background getting T. It is not
strict, only because of the skip at q = 9. The capped mode keeps the default mode's order, which
is also inside strict, but nothing needs that.

Both fall back to `plain::render` (a background channel below 0, above 4 or not a number, or a
colour above 16384, below, or 2³² pairs or more). The bound 4 on the background is a fallback
like the others: `develop`'s proof needs some bound B on the background (`Bounded`, round five,
eighth part), and no test scene comes near 4. The public contract is unchanged by it, because
`plain`'s is the stricter one (below). `demo fast` takes the same three exits (`fast::declines`, `Frame::wild`,
`Frame::crowded`), so the gate and `cex.py` test the path that carries the contract. Its
contract is `picture (strict (1 ÷ 1_000_000))`, and a strict picture at 10⁻⁶ is a strict picture
at 10⁻³, since the ε is any up to the tolerance: so `render`'s fallbacks are inside its contract
as they stand. For `render_capped`'s standard contract the strict 10⁻⁶ alone is not quite
enough: strict lets depths be out of order by a relative 2⁻²², which is up to 2.7·10⁻³ absolute
at depth 11197, beyond standard's ε = 10⁻³ (`StrictWithinStandard` needs a tolerance of 1/128
for tame scenes). `plain` in fact sorts on the f64 depth (`arrange`), so its order is off only
by f64 rounding, about 10⁻¹² absolute; a proof of `render_capped` needs that stated in
`arrange`'s contract, or a fallback that is itself standard.

## Error budget (ε = 1/1000)

The strict rules let each splat's α and colour each be off by ε, two depths be out of order by a
relative 2⁻²², and the near plane move by ε. The developed light, before rounding, may be off
by ε. The α threshold at 1/255 may go either way within ε (and, in the capped mode only, the q
threshold at 9). This is what `fast` spends:

| slack | spent by | bound |
|---|---|---|
| α within ε | Rows in f32. On the close route (`far < 256`) the centre line is off by Δ ≤ 5·2⁻¹⁶ px where \|dy\| < 2²⁴ and Δ ≤ 2·10⁻⁴ px above (FACT rows), so α is off by at most 0.61 Δ / √w ≤ 1.1 Δ ≈ 1·10⁻⁴, or 2.2·10⁻⁴ for an upright needle reaching 2²⁴ rows, because w ≥ 0.3. | 2.2·10⁻⁴ |
| | the camera-space centre m = R·pos + t by compensated sums (FACT centre): within half an ulp of each mᵢ, so the end-on needle's cancellation costs nothing; what is left is the footprint's own f64 rounding, the Jacobian's row through Rᵀ and the quaternion's rows, which the study in plain/NOTES.md ("Conditioning") found at up to 2.5·10⁻⁷ in α on tame needles (a rough count of the roundings allows about 10⁻⁶). Before, m was a plain f64 sum, off by up to 2·2⁻⁵³·4096, and α by up to 3·10⁻³ (`bench/tools/cex.py`: `loud`, `dim`) | 1·10⁻⁶ (by search, not proved) |
| | exp as P(y)⁸ (FACT exp): relative 8.9·10⁻⁶ where y ≥ −0.5725 and absolute 1.9·10⁻⁶ below, plus f32 rounding of about 12 operations | 1·10⁻⁵ |
| | the footprint `w, iw, ic, reach` stored as f32: q is off by a relative 2·10⁻⁷. The opacity is folded into the exponent as fade = ln(o)/8 in f32: the `ln` error (2·10⁻⁷) and the rounding of fade (≤ 2⁻²⁵, as \|fade\| < 0.7) move α by a relative 2·10⁻⁷ + 8·2⁻²⁵ ≈ 4.4·10⁻⁷ | 1·10⁻⁶ |
| | the far route (f64 per row, then the line rounded to f32 in tile coordinates, for the choice of vectors and the drawing alike): Δ ≤ ulp(16 + 3√w)/2 | 2·10⁻⁶ |
| colour within ε | SH in f64 with FMA, rounded once to f32: relative 6·10⁻⁸ of the colour | ≤ ε while \|c\| ≤ 16384 (see below) |
| | the view direction Rᵀm/\|Rᵀm\| in f64 is within 10⁻¹⁰ of the spec's (FACT direction); the 15 harmonics past the first have gradients that sum to under 20 on the unit sphere, and Tame bounds each coefficient by 4096 | 1·10⁻⁵ |
| order (strict: relative 2⁻²²) | the f32 of the f64 depth: relative 2⁻²³ + 10⁻¹⁰ (above). In the capped mode, read as standard's absolute ε: a step of at most 2⁻¹⁰ < ε below depth 16384; Tame bounds depths below about 11197 | relative 2⁻²³ (absolute 9.8·10⁻⁴) |
| near plane | mz > 0.2 in f64 | 1·10⁻¹² |
| develop within ε | f32 sums, below | 4.3·10⁻⁴ of the light |
| thresholds | q < reach in f32 per lane; the vector masks and the tile lists in f32/f64 with a 0.001 px margin | threshold events only |
| early stop | lazy, below: strict's `halt` (standard's `cut` in the capped mode) | none; T is below 10⁻⁴ (1 + 1.5·10⁻⁴) |

**The sums.** A pixel draws at most n ≈ 2345 + 32 splats:

- each splat it draws has α ≥ 1/255;
- it stops within 32 splats once T < 10⁻⁴;
- and (254/255)^2345 < 10⁻⁴.

Every colour is at least 0, because `shade` clamps it. So the partial sums only rise, up to the
light L. `left` loses a relative u = 2⁻²⁴ at each step. So the colour sum, the weights, and the
background term `left·bg` are each off by at most about n·u·L. Their total is 3·n·u·L ≈
4.3·10⁻⁴·L.

This matters only where L ≤ 1 + ε. Above that the pixel saturates to 255 whatever the error. So
the bound holds for any colour size, provided the background is at least 0. With a negative
background the terms would cancel. `render` then falls back to `plain::render`, which the
contract allows, since plain's picture is strict at 10⁻⁶ and so strict at 10⁻³.

**Colours above 16384** would break "colour within ε" when stored as f32. That needs SH
coefficients of about 4096 in several bands at once, which Tame allows. `project` tracks the
largest colour it stores; when one is above 16384, `Frame::wild()` is true and `render` falls
back to `plain::render`. No test scene comes near it.

**Lazy stop.** The reference stops a pixel at the splat that would leave T(1−α) < 10⁻⁴, and drops
that splat. The strict rules instead let a pixel halt before any splat once the light still to
come, T, is below 10⁻⁴ + ε, and never require it. `fast` goes on drawing, and every 32 splats
each tile looks for vectors whose lanes all have T < 10⁻⁴ (among the vectors drawn since it last
looked). Those it draws no more; when every vector is done, the tile stops.

A pixel that is still drawn after its T fell below 10⁻⁴ takes the spec's "don't halt" branch.
Where its vector is forgotten, T < 10⁻⁴, and the spec lets the pixel halt before the next splat
and give the background T, which is the `left` that `develop` uses.

Compared with the reference's exact stop, a pixel moves by at most α·T·|c − bg| with T < 0.01.
That is up to about 2.5·C levels, and the gate measured up to 4. Compared with an oracle that
never stops, it moves by under 10⁻⁴·C. The gate therefore compares with an oracle that has no
early stop (`--nostop`).

## Facts for the proof

- **q-region.** With s = b/c, w = det/c and c ≥ 0.3:
  - q = (dx − s dy)²/w + dy²/c, and w ≥ 0.3.
  - det = |a1×a2|² + 0.3(|a1|²+|a2|²) + 0.09, by Lagrange's identity.
  - Below reach = 2 ln(255 o), α ≥ 1/255, so the pixels drawn are all the ones the spec must
    draw, and some it may: the strict rules leave a splat out only by its α. In the capped mode
    reach = min(9, 2 ln(255 o)); at q ≥ 9 − ε only the standard rules allow a skip.
- **reach.** 255·o ≥ e^4.5 ⇔ 2 ln(255 o) ≥ 9. `ln` (an atanh series after taking out the power of 2) is within 2·10⁻⁷ on [1, 256). Any reach within [exact − 0.45, exact + 0.58] would satisfy the spec at ε = 10⁻³. That slack is not used.
- **exp.** On y ∈ [−0.5725, 0], P(y) = 0.99999899 + 0.99991989 y + 0.49893129 y² + 0.16152750 y³ + 0.03118809 y⁴ is within a relative 1.1·10⁻⁶ of e^y. So P(y)⁸ is within 8.9·10⁻⁶ of e^{8y}. Here y = fade − q/16 with fade = (ln(255 o) − ln 255)/8 ≤ 0, so that e^{8y} = o e^{−q/2} = α. Inside the region q < 2 ln(255 o), so y > −(ln 255)/8 = −0.6927, in both modes (up to f32 rounding); on [−0.6927, −0.5725], P(y)⁸ is within a relative 4.6·10⁻⁴ but an absolute 1.9·10⁻⁶ of e^{8y}, since e^{8y} < 0.011 there. The range is the one the earlier code, which multiplied by o after the exp, had uncapped; folding o in only moves the capped mode's low-opacity lanes into the part already covered. Lanes with q ≥ reach are masked to α = 0 before P can leave the range.
- **rows.** `draw_all` takes a splat by one of two routes, chosen by far = |x − x0| + |s|·max|dy| over the splat's rows in the tile (f64).
  - Close (far < 256): the rows of a group are dy = f32(first − y) + lane, then line = centre + s·dy and base = fade − dy²·ic/16 in f32 (one FMA). dy is off by at most ulp(dy) where |dy| < 2²⁴, and by at most 7 + ulp(dy)/2 ≤ 2⁻²¹|dy| above (the lane is lost in the rounding there; an upright needle can have |dy| up to about 4·10⁹ with s ≈ 0). With |centre| < 256 and |s·dy| < 256 the line is off by at most 5·2⁻¹⁶ px where |dy| < 2²⁴, and by at most 2⁻¹³ + 4·2⁻¹⁶ ≤ 2·10⁻⁴ px in all; the base by 4u·(\|fade\| + dy²·ic/16) plus the relative 2⁻²⁰ of dy²·ic that dy's error carries.
  - Far (far ≥ 256): the line of each row is worked out in f64 from x − x0, s and the row, and rounded once to f32, both to choose the vectors and to draw them; the span and base of each drawn row likewise. Off by ulp(16 + 3√w)/2 in tile coordinates. (Before the fix in round five's fourth part, the vectors were chosen from the f32 line of the close route, which loses pixels when centre and s·dy are each about 10⁷ or more and cancel: `cex.py`'s `far`.)
- **vectors.** A vector of a row is skipped only if, in f32, the lane nearest the centre line has dx² ≥ span, or the row has t ≤ 0. The line is the route's own (close: within 2·10⁻⁴ px; far: the f64 line rounded), so such a lane is within that of where its q is reach; t and span take dy from f32 (above), off by a relative 2⁻²⁰ of dy²·ic ≤ reach. So the lane's q is within a relative 2·10⁻⁶ of reach (α within 10⁻⁷ of 1/255), and a skip can only drop a threshold event. Vectors are only a choice of work; each lane decides for itself. The rows are chosen from hy in f32 (relative 2⁻²⁴): a row left out has dy²·ic ≥ reach (1 − 2⁻²³), so q ≥ that too.
- **centre.** m = R·pos + t, each row by `exact_row` (`exact_row4` lane by lane): R, pos and t
  hold f32s, so the three products are exact in f64, and the four terms are summed with TwoSum
  (s + e = a + b exactly, barring overflow: `facts/specs/Sums.antt`, `two_sum_steps`, stated over the operators' contracts so that `two_sum` and each lane of `two_sum4` can cite it as written; `f32_product_real` there gives the products exactly, and `sum_relative` the last addition, which is how plain's `exact_row` is proved within half an ulp) and the errors added
  back (Ogita, Rump and Oishi's Sum2): mᵢ is within half an ulp of itself plus
  (3·2⁻⁵³)²·(|Rᵢ|·|pos| + |tᵢ|) ≤ 10⁻²⁷. Tame bounds every term by 4096·(1 + 2⁻¹⁰), so nothing
  overflows. As a plain f64 sum, mᵢ was off by up to two roundings at 4096, and an end-on needle
  (m.x ≈ 10⁻¹⁰ after 4096 − 4096 cancels) carried that into a₁ₓ with the gain
  S·fx/m.z² ≈ 1.6·10¹⁰: α off by 3·10⁻³ (`loud`, `dim`). Cost: 12 more f64 additions per row; the
  projection stage is 0–8 % slower and the total 0–3 % (Results, round six). The keys and the
  near-plane test use the same m.
- **direction.** The spec takes the view direction of the harmonics from the camera-space
  centre m = R·pos + t (the vector whose z is tested against the near plane): it is
  Rᵀm/|Rᵀm|, with Rᵀm = right·mx + down·my + ahead·mz. `project` computes m in f64 from the f32
  inputs, and Rᵀm from it, in both of its paths. Nothing cancels in the direction itself; the
  error comes only from m:
  - each mᵢ is within half an ulp of itself (FACT centre; as a plain sum it was off by at most
    about 4u(|Rᵢ||pos| + |tᵢ|) ≤ 4u·11200 ≈ 5·10⁻¹², which the bounds below still cover);
  - Rᵀ stretches that by at most 1.002√3, and adds 3u of |Rᵀm| in rounding; |Rᵀm| ≥ 0.99|m| for
    a nearly orthonormal R, and |m| ≥ mz > 0.2, so Rᵀm is off by a relative 5·10⁻¹¹;
  - the normalisation (a sqrt and a divide) doubles that and adds a few u: the direction is
    within 10⁻¹⁰ of the spec's.
  - For an exactly rigid camera this is the old (pos − eye)/|pos − eye|, which subtracted the
    eye from the centre and was ill-conditioned for a Gaussian near the eye; the spec no longer
    has the eye.
- **bins.**
  - A splat's box covers the pixel centres within (x ± hx, y ± hy), with hx = √(a·reach), hy = √(c·reach), and a margin of 0.001 px. A splat whose box holds no pixel centre is dropped.
  - A box one tile wide or one tile high meets its region in every tile it covers, so all of them are listed.
  - Otherwise, for each row of tiles, the region's x-extent over the dy interval of that row's pixel centres is found at clamp(±widest). Here widest = b·√(reach/a), and x ± (s dy ± √(w(reach − dy²/c))) is concave in dy. The extent is widened by 0.001 px.
  - Far centres (checked for |x|, |y| up to about 4·10⁹ px, round five's fourth part). The box and the extents are in f64 from x, y, s: at 4·10⁹ an f64 step is 5·10⁻⁷ px, and x + s·dr cancels to within a few of those, well inside the 0.001 px margin. widest is rounded to f32, a relative 2⁻²⁴ (up to about 240 px of dy at 4·10⁹), which looks dangerous, since a needle's rightmost point is sharp in dy; but the chords of an ellipse at a fixed x have their midpoints on the diameter through its rightmost point, so the region scaled by k = 1 − 2⁻²³ about the centre has its rightmost point in the band at a dy that the rounded widest still covers: what is dropped has q ≥ reach (1 − 2⁻²²), threshold events. hy as f32 clamps the band the same way (relative 2⁻²⁴). The box takes the f64 reach while the lanes take the f32 one; the extra sliver has q ≥ the exact reach, where the spec may leave the splat out.
- **order.**
  - Keys are the bits of the f32 of the f64 depth, which rise with the value for positive floats.
  - The sort is stable, with ties in scene order. It sorts on (key − least key) with passes of ≤ 12 bits.
  - Two splats out of depth order have d1 ≤ d2 (1 + 2⁻²³ + 10⁻¹⁰), inside strict's relative 2⁻²² (see The rules); in absolute terms |d1 − d2| ≤ ulp_f32(d) ≤ 2⁻¹⁰ < ε, because d < 11197 under Tame, which is what the capped mode's standard order uses.
  - Chunks of the scene keep their scene order through the first pass, as each thread takes whole chunks in order.
- **shares.** Each thread writes only the `&mut` parts it was given, which the borrow checker
  keeps apart; what is left to prove is that the parts are where the stage needs them:
  - project: each chunk owns its slots (`take` of its length), and its thread holds them;
  - sort: each (digit, thread) gets the run of the output that the prefix sums, digit by digit
    and within a digit thread by thread, give it; a thread writes exactly its histogram's count
    of keys of each digit into its run;
  - bin: a band of rows of tiles owns the run of `list` from the start of its first tile to the
    start of the tile after its last (the prefix sums of the counts);
  - raster: a row of tiles owns its 64 rows of the picture.
- **counts.** The pairs that `project` counts for a splat are exactly those `bin` writes: both
  use the same box, and the same `columns` ranges, which `project` stores. So each tile's list is
  filled exactly to the start of the next.
- **stop.** The lazy stop above. The tile looks every 32 splats, but only at the vectors drawn
  since it last looked: the others' light left is what it was then, so they would pass again.
- **develop.** light = colour + left·bg, then byte(v) = ⌊255·clamp(v, 0, 1) + 0.5⌋.

## What is not proved

All of it. The facts above are the plan of the proof. The parts most likely to need care:

- the f32 error of the rows and lanes;
- the concavity argument in binning;
- that each thread's part has the length the stage needs (FACT shares and counts).

## Proof

Round four started the proof. `fast` stays `proved = False`; the goals below come from
`fast.dev` with both `proved` flags flipped for one run (the helper `dev.sh` in the scratch
directory). Default tactic: `auto` (`proofs/Lib.antt`). Nothing else is in `proofs/` yet, and
`specs/` is empty: no stage has a contract yet, so the counts below are of safety goals, not of
the picture.

### Where it started

On the starting tree (no tactic, no proofs) the prover reported 845 open goals in 35 functions,
and four statements that no rule proves, all from the threads or the timers:

- `threads::Shared::put` and `part` make or follow a raw pointer (the disjoint writes);
- `threads::trampoline` reads its closure back through a raw pointer, and `Pool::run` stores a
  function pointer that needs `T: 'static`;
- `raster::draw_all` transmutes `[f32x8; 8]` to `[f32; 64]` (three times), which needs a proof by
  hand;
- `Frame::sort` reads `Instant::now` and `draw` asks `available_parallelism`, both IO, which
  would make the functions around them `#[unconfined]` (and then `render` could promise nothing).

### The threads, rebuilt (round four)

All of those are gone, and nothing in `fast` is `unsafe`:

- `threads.rt` is now `each(parts, work)`: it halves `parts: &mut [W]` with `split_at_mut` and
  runs the halves with `std::thread::join`, recursively, so n parts run on n threads (this one
  does the last). `take(&mut rest, len)` cuts the next `len` elements off a `&mut [T]`. Each stage
  builds its parts with `take` before it starts: one per thread, holding the thread's `Worker` and
  its `&mut` share of each output. `threads.rt` is fully proved (`--only threads` leaves no goal):
  `each` requires `F-Fn.pre work a` for every argument, and the closures' own goals become the
  callers' `each-requires-*` goals.
- project: chunk j goes to thread j mod n (static, instead of claiming chunks through an atomic),
  with its slots of `found`, `found_places` and `keys` and its entry of `found_counts`. Whole runs
  of chunks per thread were tried first and cost 2–7% of the stage at 2 threads (bicycle
  35.0 → 37.1, synth_big 60.3 → 64.4 ms), since culled Gaussians cost less and runs are uneven.
- sort: one thread scatters into `to` by index, as before. With more, the scatter's output is cut
  into one run per (digit, thread), digit by digit and within a digit thread by thread (exactly
  the prefix sums that made the old indices), and each thread gets its runs as a `Vec<&mut [u64]>`
  (`scatter_runs`). The gather of the places is split into one run per thread.
- bin: each band of rows of tiles gets the run of `list` that holds its tiles' lists (contiguous,
  as tiles are numbered by rows); slots are kept relative to the run's start.
- raster: a row of tiles is 64 whole rows of the picture, so the picture is cut into rows of tiles
  and these are dealt to the threads, heaviest first (by pairs, plus 64 a row), each to the thread
  with the least so far. This replaces claiming one tile at a time from an atomic counter. The
  picture is now zero-filled before drawing (it was left uninitialised with `set_len`).
- The transmutes are replaced by `lines[g].as_array()[k]`; the timers in `Frame::sort` are gone
  (the demo times the stages); `render` uses a fixed 8 threads (`THREADS`), since asking the system
  is IO. The demo still chooses its own count (`SPLAT_THREADS`).

Pictures: every camera of the six scenes is the same bytes as the starting build at 1, 2, 3 and 4
threads (104 of 104, `same.sh`), and the gate passes 52 of 52 at 1 and 2 threads.

Cost, in ms: the starting build → this one, each stage's median of 7 frames, the lower of 3
runs alternated with the other build in the same minute, mean of cameras 0 and 1; 1 thread on
CPU 0, 2 threads on CPUs 0–1 (`ab.py` in the scratch directory):

| threads | scene | project | sort | bin | raster | total | total change |
|---|---|---|---|---|---|---|---|
| 1 | synth_small | 1.71 → 1.84 | 0.14 → 0.14 | 0.21 → 0.21 | 4.67 → 5.08 | 6.82 → 7.17 | +5.1% |
| 1 | bicycle | 63.70 → 63.84 | 11.81 → 11.78 | 10.27 → 10.20 | 119.81 → 126.70 | 205.80 → 212.92 | +3.5% |
| 1 | hornedlizard | 48.50 → 48.83 | 12.79 → 12.84 | 5.20 → 4.99 | 86.75 → 91.47 | 153.37 → 159.08 | +3.7% |
| 1 | saint-germain-villas | 28.93 → 29.96 | 5.25 → 5.10 | 5.64 → 5.74 | 83.45 → 89.00 | 125.48 → 130.13 | +3.7% |
| 1 | knock-community-hall | 99.11 → 100.57 | 26.98 → 26.87 | 18.95 → 18.66 | 208.24 → 220.95 | 356.61 → 372.79 | +4.5% |
| 1 | synth_big | 119.64 → 121.23 | 36.09 → 36.45 | 14.31 → 14.46 | 120.52 → 126.55 | 292.61 → 305.12 | +4.3% |
| 2 | synth_small | 0.65 → 0.74 | 0.16 → 0.16 | 0.23 → 0.22 | 1.88 → 2.12 | 2.96 → 3.29 | +11.0% |
| 2 | bicycle | 33.34 → 36.31 | 6.85 → 8.23 | 8.17 → 8.31 | 61.41 → 65.61 | 110.29 → 118.31 | +7.3% |
| 2 | hornedlizard | 25.00 → 25.70 | 6.93 → 7.35 | 4.28 → 4.25 | 44.89 → 47.23 | 81.97 → 85.31 | +4.1% |
| 2 | saint-germain-villas | 16.39 → 17.23 | 3.44 → 3.85 | 3.92 → 3.96 | 43.39 → 46.45 | 67.31 → 71.12 | +5.7% |
| 2 | knock-community-hall | 51.59 → 52.73 | 14.71 → 14.74 | 14.21 → 14.28 | 105.80 → 112.66 | 187.33 → 194.79 | +4.0% |
| 2 | synth_big | 63.01 → 66.19 | 18.70 → 21.51 | 12.84 → 12.48 | 63.51 → 67.56 | 159.22 → 166.46 | +4.6% |

The persistent pool and the dynamic claims are what the prover can't take as written: claiming
through an atomic needs a hand proof of the counter's ownership (`rattle/tests/programs/counter`),
and a pool that outlives the stage needs `'static` work. What each stage lost:

- **sort, 2 threads:** in the table +0 to +2.8 ms (bicycle 6.9 → 8.2, synth_big 18.7 → 21.5,
  knock unchanged); in other runs knock went 14.0 → 15.1 and 15.0 → 19.0 ms. Building 2 × 4096
  runs per pass is cheap; the cost is the scatter through a run's slice (`runs[d][next[d]]`: an extra load per key, and a
  64 KB table of slices beside the 16 KB of counts). A variant in which each thread writes a band
  of digits and reads all the keys was worse (knock 15.0 → 27.8 ms).
- **raster, 2 threads:** whole rows of tiles dealt by pairs, against tiles claimed one at a time:
  +5–7% on the stage, much of it the 1-thread loss below. The first version (contiguous bands,
  as bin's) cost up to +40% (saint-germain 44.6 → 62.0 ms), so the rows are dealt out instead.
- **project, 2 threads:** chunks dealt in turn against claimed chunks: +1–9% on the stage in the
  table (bicycle 33.3 → 36.3 ms); in a direct A/B of the two static versions, dealing in turn was
  within noise of the starting build (bicycle 35–39 against 35–40 ms, synth_big 64–71 against
  64–67).
- **small scenes:** each stage starts its threads (`thread::join`) instead of waking a pool;
  synth_small at 2 threads went 3.0 → 3.3 ms (+11%; +20% in another run), spread over the
  stages.
- **1 thread: the raster, +5–9%; the total +3.5–5%.** No thread is started. Most of it is
  the transmutes' replacement: on saint-germain camera 0, 1 thread, the raster took 81–83 ms in
  the starting build, 87–93 with `as_array()[k]` and 82.5–84.5 with the transmutes put back (a
  measurement only). Reading the lanes with `to_array()[k]` (92–99), copying the groups into
  `[[f32; 8]; 8]` (89–93) or writing a flat `[f32; 64]` (93–102) were worse. A
  hand proof of the transmute (`draw_all-transmute-*` in `Invariants.antt`) would win it back.

The machine was noisy throughout (the other agent's three processes on CPUs 2–3): the same A/B
pair moved by up to 15% from one minute to the next, so differences under about 5% are not
resolved.

The faster, unprovable version is the starting commit's (`threads.rt`, `Frame::project`,
`raster`, `bins::sort` at 67c23a720); it was not kept beside the new one, since keeping it in the
crate would keep the raw-pointer statement that no rule proves. Ways to win the sort back,
untried: a scatter whose per-digit cursor is an index into one `&mut [u64]` per thread built from
the runs' lengths (`Slots`-like), or the scatter in an `asm fn`.

### Two overflows found and fixed

Both are reachable from `Tame` inputs; neither touches the test scenes (same bytes):

- **pairs beyond 2³².** `bin` summed the pairs of all tiles in a u32. A tame scene can have more
  than 2³² (splat, tile) pairs: a picture of 32768 × 32768 has 2²⁰ tiles, so about 4100
  Gaussians of scale 4096 in front of the camera, each covering it, give over 2³². The sum then
  wrapped, the lists' starts were wrong, and (through the old raw pointers) threads wrote outside
  `list`. Now the sum is a u64; past u32::MAX `bin` makes no lists, the frame is `crowded`, and
  `render` falls back to `plain::render` (whose contract is stricter than `render`'s).
- **`Place::at` beyond 2²⁸.** `at` packs the worker in 4 bits and the start of the splat's rows
  in its worker's `ranges` in 28. A worker's `ranges` grows by one entry per row of tiles of each
  splat more than one tile wide and high, up to 512 a splat on a tall picture, so about 520 000
  such splats on one thread pass 2²⁸ and `at` overlapped the worker bits. Now `project_all` reports
  the chunk as wild past 2²⁸ (fallback to plain), and `project` clamps the threads to 16 (the 4
  bits); render uses 8.

### The goals now

Open goals, all of them safety goals (no stage has a contract yet). Every row is `fast.dev` on
the whole crate:

| tree | open goals | functions |
|---|---|---|
| start (67c23a720, no tactic), plus 4 statements no rule proves | 845 | 35 |
| threads without raw pointers, IO gone, `auto` as the default tactic | 724 | 30 |
| transmutes gone, clauses on `threads::each`, the overflow fixes | 705 | 29 |
| `project.rt` in the Rust dialect (as plain's `project.rt` is) | 243 | 16 |
| `requires` on `Tile::start`, `draw`, `draw_all`, `develop` (tile sizes) | 239 | 14 |
| project's chunks dealt in turn (fewer `take`s and index goals) | 234 | 14 |

**Read the last line with care.** In the dialect an overflow or a bad index aborts at run time,
a float cast rounds, and a NaN is not a goal at each operator: the contracts have to rule NaNs
out instead (plain does the same, see its `lib.rt`). So 462 goals did not get proofs: 300 NaN goals
and ~180 cast goals move into the contracts of `project` (finite, bounded splats from a tame
scene), and ~40 overflow and index goals of `project` become checks that abort. It cost nothing
measurable in `project`. In `raster.rt` the dialect's checks cost about 6% of the raster (bicycle,
1 thread, 132 → 140 ms), so `raster.rt` stays plain Rattle and keeps its goals. Removing the one
`#![dialect(Rust)]` line in `project.rt` brings the 705 back.

By function and kind, on the current tree:

| function | open | (a) arithmetic: overflow, index, cast, NaN | (b) structural | (d) picture |
|---|---|---|---|---|
| `raster::Tile::draw_all` | 47 | 45 (24 NaN, 15 casts, 6 overflow, 2 index) | 2 (ids < splats) | |
| `bins::sort` | 40 | 35 | 5 (key ≥ base, runs' lengths) | |
| `Frame::raster` | 37 | 29 | 8 (starts in range, rows' lengths) | |
| `bins::bin` | 36 | 32 | 4 (slots inside the band's run) | |
| `Frame::project` | 23 | 12 | 11 (the `take`s, chunk slots) | |
| `Frame::probe` (debugging only) | 15 | 15 | | |
| `raster::Tile::develop` | 10 | 10 | | |
| `Frame::sort` | 7 | 4 | 3 (`visible ≤` the buffers) | |
| `bins::scatter_runs` | 6 | 4 | 2 (the histogram counts exactly) | |
| `bins::scatter` | 5 | 3 | 2 (the same) | |
| `bins::part` | 5 | 5 (n·(i+1)/parts ≤ n) | | |
| `render`, `render_capped` | 2 | | | 2 |
| `Frame::bin` | 1 | | 1 | |
| **total** | **234** | **~194** | **~38** | **2** |

(c), real-number facts, has no goal yet: those come with the contracts. The `each-requires-*`
goals are the threads' bodies' own goals, which `each`'s `requires` hands to the caller; they are
counted by what they ask.

**(e) false as written, but not bugs** (fixed in round five: `round32` and `byte` call `FloatCast::cast`, below): in plain Rattle `x as f32` on an f64 asks that x be an
f32 exactly, and `v as u8` on a float that v be whole. `draw_all` has 6 such f64 → f32 casts
(`centre`, `s`, `dy`, `line8`, `base8`, `span`), which round on purpose, and `develop` 3 casts to u8 of
255 v + 1/2, which truncate on purpose. These goals are false for most inputs. The code does what
NOTES says (the compiled cast rounds or truncates), but the proved build needs a cast that says
so: the dialect, or the rounding cast that the dialect's `as` calls (`FloatCast` in
`rattle/library/core/src/num/casts.rt`, no precondition, `IsRounded binary32`; whether plain
Rattle code can name it was not checked).

Nothing else looked false. In particular the shifts (`hit << (first + 8 j)`, below 64 as the rows
of a tile are), `key − base` (base is the least key), and the u32 counts per tile (≤ the
Gaussians, below 2³² under Tame) all hold given invariants that the code keeps.

### What each class needs

- **(a), the cheap part.** Loop invariants with the bounds the code keeps (rows < 64, v < 2,
  `next ≤ 128`, `first + 8 j ≤ last ≤ 63`), and `requires` on the small functions (`part`:
  i < parts and n·parts < 2⁶⁴, plus a lemma that n·i / parts is monotone in i; `Tile::draw`:
  k < 128; `develop`: y0 + rows ≤ 64 and x0 + columns ≤ width). The camera's size (≤ 32768, so
  width · height < 2³⁰) has to reach `Frame`'s methods, either as a `requires` (they are `pub`,
  and the demo calls them) or as an invariant of `Frame`. The NaN goals of `draw_all` need the
  splats' fields to be finite and bounded, which is a contract of `project` (below).
- **(b).** Mostly lengths: that the parts `take`n add up to the buffer (sums of `part`), that the
  histogram counts the keys exactly (so each run is filled exactly), that `project`'s per-tile
  counts are the pairs that `bin` writes (FACT counts), and `visible ≤` the lengths of `found`,
  `places` and `keys` (an invariant of `Frame`, or `Frame` split so that each stage returns what
  the next reads). Then the sort's permutation and stability (as `plain`'s `arrange` and the
  library's sort proofs, `rattle/library/core/proofs/Sequences`).
- **(d).** `render`'s two `returns`, which need everything: the stage contracts below and the
  error budget of this file.

### The contracts to state

Round five stated the structural halves of 1, 2 and 4 (below, "Round five"); the rest are not
written yet. In the order a proof needs them, each true for every tame input as far as this
round can see:

1. `project::project_all` (per chunk): for each Gaussian g of the chunk, either it is culled
   (`Culled`, or o ≤ 1/255, or its box holds no pixel centre) and has no splat, or its `Splat`
   shadows the spec's splat: centre within the bound of plain's `Centre`, w, iw, ic as the
   footprint of FACT q-region within a relative 2·10⁻⁷, `reach` within 2·10⁻⁷ of 2 ln(255 o),
   `fade` within 4.4·10⁻⁷ of ln(o)/8, colour within plain's `Hue` (and `wild` set if above 16384);
   its key is the f32 bits of its f64 depth above its slot; its `Place`'s box and rows of
   columns cover every tile its region meets (FACT bins), and the per-tile counts grow by exactly
   the tiles listed. All fields finite (this is what removes the NaN goals downstream).
2. `bins::sort`: the result is a stable permutation of the visible keys, sorted by their upper
   32 bits (FACT order).
3. `Frame::sort`'s gather: `places[k]` is the place of the k-th key.
4. `bins::bin`: for each tile t, `list[starts[t]..starts[t+1]]` is the ids of the places whose
   box and columns meet t, in the order of `places` (FACT counts, bins).
5. `raster::Tile::draw_all` then `develop`: each pixel of the tile is the byte of a value that a
   strict picture at ε allows for that pixel with the tile's list as its splats in that order
   (FACT q-region, vectors, rows, exp, stop, develop, and the sums).
6. `render`: from 1–5, `picture (strict (1 ÷ 1000))`, and from the fallbacks' contracts.

The ray tracer's `fast/specs/Bands.antt` and `Threads.antt` show the shape for the threads: a
per-part `ensures` that `each` composes. `each` now states it (round five) and proves it.

### Estimate of what is left

Class (a) and the length parts of (b): one to two weeks of the usual loop (invariants first,
twenty runs a function), most of it in `draw_all`, `sort` and `bin`. The stage contracts 1–4 and
their proofs: a few weeks, reusing plain's `Refines` and `facts`. Contract 5 and the float error
budget (rows in f32, `exp16`, the f32 sums, the lazy stop) are the bulk: weeks to months, and the
part most likely to need code changes (margins, or f64 where f32 can't be bounded cleanly).

### Round five: render's path, the lane reads, the first stage contracts

**The demo goes through `render`'s decisions.** `demo fast` drove `Frame` stage by stage and
skipped `render`'s three exits to `plain::render`, so the gate and `cex.py` tested a path with no
contract (on `loud`, background −672, it gave 128 where `render` hands the scene to plain, which
gives 0). Now `render`'s private `draw` and the demo's `fast_mode` make the same calls in the
same order with the same three tests: `fast::declines(camera)` (new, `pub`: a negative
background), `Frame::wild()` after `project`, `Frame::crowded` after `bin`; a frame handed over
is timed as "plain" and says why. The two copies of the sequence (five lines each) have to be
kept in step; a comment in each says so. New modes: `fast-capped` (`render_capped`'s path, the
same as `fast` with `SPLAT_CAP=1`), and `fast-render` / `fast-render-capped`, which call
`fast::render` / `render_capped` themselves (8 threads, timed as a whole). Every camera 0–3 of the
six scenes is the same bytes from `fast` (2 threads) as from `fast-render`, and from
`fast-capped` as from `fast-render-capped` (cameras 0–1).

*Thread count.* `render` uses `THREADS` = 8; the demo uses `SPLAT_THREADS` (default: every
processor). The pictures are the same bytes at any count (`same.sh`, and the gate compares 1 and
2), but nothing proves that. A proof of `render` needs nothing about it, since `render` fixes the
count. For the demo's pictures to be covered by `render`'s theorem, either the stage contracts
are stated for any count from 1 to 16 (as they are written: none mentions the count) and
`render`'s proof is made generic in it (a private `draw_with(threads)` that `render` calls with
8 and the demo with its own), or the demo calls `fast-render`. The stage contracts below are
written so that the first works.

`cex.py check … fast` on this build: 0 misses on all five scenes (`loud` goes to plain and gives
0; `dim` 160 in 159..161). The demo of 0f91b3e9f missed `loud` (128) and `dim` (162); that of
cde8f9e19 (exact m, demo still stage by stage) misses neither, since `loud`'s error came from m.

**The raster's lane reads, won back safely.** The groups' `lines`, `spans` and `bases` are now
flat `[f32; 64]` arrays, each group's vector stored with `copy_to_slice(&mut lines[8 j..])` (one
store; its contract is `slice.new ≡ self ++ drop 8 slice.old`), and read back as `lines[r]`.
No transmute, no `as_array`; the bound goal `8 j ≤ 64` replaces `j < 8`, so the goal count is
unchanged. Same bytes. Time, 1 thread on CPU 0, lower median of 3 alternated runs, mean of
cameras 0 and 1, ms (`abn.py` in the scratch directory):

| scene | stage | 67c23a720 (transmute, pool) | 0f91b3e9f (`as_array`) | cde8f9e19 (+ exact m) | this round |
|---|---|---|---|---|---|
| bicycle | raster | 122.8 | 130.2 | 130.2 | 124.7 |
| bicycle | total | 220.0 | 233.3 | 228.2 | 220.3 |
| saint-germain-villas | raster | 83.8 | 89.5 | 89.8 | 85.0 |
| saint-germain-villas | total | 128.4 | 133.8 | 135.8 | 127.9 |

Writing the flat arrays lane by lane (round four's try, 93–102 ms on saint-germain) was slow; a
whole-vector store is not. On all six scenes against cde8f9e19 (2 runs each, alternated), the
raster is 1–6% faster at 1 thread and 2–6% at 2, except synth_small (3.41 → 3.48 and 2.05 → 2.17
ms, within its noise); totals −6% to +1.6%.

**Rounding casts.** The 6 f64 → f32 casts of `draw_all` and the 3 float → u8 casts of `develop`
(class (e) below) now call `round32` and `byte` (in `raster.rt`), which call the library's
`FloatCast::cast` (`core::num::casts`, no precondition; f64 → f32 rounds to nearest,
`IsRounded binary32`; float → u8 truncates and saturates, as the compiled `as` did). Same bytes,
same speed (the A/B above includes them); 9 goals fewer.

**Contracts stated** (`specs/Stages.antt`; all elaborate with `dev.sh`; none is proved):

- `threads::each` (and `each_from`): `ensures same_length` and `ensures done`: for every i, with
  a = `parts.old[i]` and b = `parts.new[i]`, `F-Fn.post work (i, {old = a; new = b})`. **Proved**
  (`proofs/Threads.antt`: the halves from `split_at_mut` and `join`, with `at_take`, `at_front`,
  `at_back`, `take-append-drop`); `--only threads` leaves no goal.
- `project::project_all`: `ensures stage { Projected first (length gaussians) result.0 splats
  places keys }`: count ≤ n; each of the first `count` splats `Finite` (all twelve fields); the
  k-th place's id and key's low 32 bits are `first + k`. Open: 1 goal (the dialect gives
  `project_all` no loop invariants yet). Not yet stated: the meaning of the numbers (plain's
  `Shadows` with fast's bounds), the box, `ranges`, the per-tile counts (`Boxed` and `Counted`
  below are what `bin` asks of them).
- `bins::sort`: requires `0 < length workers`, `length (shown 0 counts keys) ≡ visible` (the
  visible keys, chunk by chunk), room in `keys` and `spare`, and `Spans` (some found worker's
  `low` ≤ each key's top half, some found worker's `high` ≥ it); ensures `Sorts`: the first
  `visible` of the buffer that the result names (`spare` if true) are a permutation of the
  visible keys, in rising order. As the slot in the low half rises through the input (by
  `Projected`), rising u64 order is the stable order by the depth's bits (FACT order). Open: 2
  goals for it (the two returns).
- `bins::bin`: requires `0 < length workers`, `columns · rows < 2³¹`, `Boxed` (every box inside
  the tiles, x0 ≤ x1, y0 ≤ y1, and for a wide box a `ranges` entry for each row whose last column
  ≤ x1), `Counted` (each worker's `counts` has every tile, and their sum at tile t is the length
  of `listed ranges places tx ty`); ensures `Bins` when it returns `Some total`: `starts[tiles]`
  is total and tile t's run of `list` is exactly `listed …`, the ids of the places that `meets`
  it, in the order of `places`. Open: 1 goal; its callers (`Frame::bin`) get the 4 requires.
- `raster::Tile::draw_all`: `requires finite` (every splat of `splats` is `Finite`). The 24 NaN
  goals are not closed by it yet: each needs the copy `chunk` to keep the splats' finiteness
  (a loop invariant over the copy loop) and a lemma that a sum or difference of finite floats is
  not NaN (then a product of finite numbers with a bounded one, for the f32 group setup).

Not stated: the gather in `Frame::sort` (3), `draw_all` + `develop`'s pixels (5), and a `Frame`
invariant that carries 1 → 2 → 4 → 5 between the stages (the callers' new requires goals, below,
need it: `Frame::sort` 7 → 11, `Frame::bin` 1 → 5, `Frame::raster` 37 → 38).

**Goals** (`dev.sh`, whole crate):

| tree | open goals | functions |
|---|---|---|
| 0f91b3e9f (end of round four) | 234 | 14 |
| cde8f9e19 (exact m; the new functions are in the dialect) | 234 | 14 |
| `each`'s ensures, proved | 234 | 14 |
| + the contracts of `project_all`, `sort`, `bin` | 241 | 15 |
| + rounding casts in `draw_all`, `develop` | 232 | 15 |
| + `draw_all`'s `requires finite` | 233 | 15 |
| + `develop`: `requires fits`, loop invariants (`proofs/Invariants.antt`), two overflow answers (`proofs/Develop.antt`) | 227 | 14 |

`develop` is now proved (`--only raster-impl-Tile-develop` leaves no goal). Its `requires fits`
(x0 + columns ≤ width, y0 + rows ≤ 32768, width ≤ 32768, (y0 + rows)·width ≤ the length of
`out`) holds at its one call, where y0 is 0 and `out` is the row of tiles' rows·width pixels;
the 32768 is Tame's bound on the camera, which `Frame::raster` has to be given (an open goal
there).

By function now: `draw_all` 41, `bins::sort` 40, `Frame::raster` 39, `bins::bin` 34,
`Frame::project` 23, `Frame::probe` 15, `Frame::sort` 11, `scatter_runs` 6, `Frame::bin` 5,
`scatter` 5, `part` 5, and 1 each in `render`, `render_capped`, `project_all`. By kind
(classify.py): 47 overflow, 49 bounds, 24 NaN, 14 f32 → f64 (each asks that the f32 be defined, not NaN, which `Finite` gives; `probe` has 9), 3
int casts, 2 float → int (`draw_all`'s `top as u32`, `bottom as u32`, which hold as they are
whole and in 0..63), 6 picture or stage returns (`render`, `render_capped`, `project_all`,
`sort` ×2, `bin`), 82 other (lengths, the `take`s, the callers' requires). The f64 → f32 class is
gone.

**What each open part needs next**, cheapest first:

- `bins::part` (5 overflow): `n·(i+1) ≤ n·parts` needs i < parts, which a closure run by `each`
  can't know, since `each` requires `F-Fn.pre` for every index. Either `each` requires the pre
  only for i < length parts (and passes that on), or `part` takes i < parts as a clamp.
- The NaN goals of `draw_all`: as above.
- The callers' new requires: a `Frame` invariant, or `Frame` split so that each stage returns
  what the next reads.
- `sort`'s and `bin`'s returns: loop invariants of the histograms and the scatters (FACT shares),
  then the permutation (as `plain`'s `arrange`) and the order.

### Round five, second part: `part`, the gather, the tile's pixel contract, the plan of `render`

**`each` asks for less.** `threads::each` now requires `F-Fn.pre work (i, w)` only for
i < length parts (it was every i), and still proves its `ensures done`. So a closure may require
`i < parts`: the gather's and the sort's histogram closure do. `bins::part` requires i < parts,
computes in u128 (n·(i + 1) can't overflow), and ensures start = n·i / parts,
start + count = n·(i + 1) / parts ≤ n. Its 5 goals are closed (by `auto`). Same bytes; time within
noise (part runs a few times a pass).

**The gather** is now its own function, `gather(from, sorted, places, parts)` in `lib.rt`
(`#[inline(always)]`, the same code), with `ensures gathered { Gathered from sorted places }`
(`places[k]` is `from[slot of sorted[k]]`) and `same_length`, requiring 0 < parts ≤ 16, room in
`sorted`, and every slot inside `from`. Open: its return (1) and 2 goals on the pieces' lengths,
and 3 bound goals in its closure, which need the pieces' lengths (the sums of `part`) carried
into the closure.

**The tile's pixel contract** (`specs/Tiles.antt`), stated on `draw_all` and `develop`, both now
`<level l>` (the statements are in `Type 1`):

- `Stands scene camera s i`: splat `s` stands for Gaussian i: the spec's splat of i exists,
  the stored colours are within ε of its colour, and at every pixel centre fast's α
  (`fα` = clamp(e^{8·fade − fq/2}) with `fq` = (dx − s·dy)²/w + dy²/c from the stored floats)
  is within 10⁻⁶ of the spec's α, at least 1/255 − ε where fq < reach, and below 1/255 + ε where
  not. This is the numerical half of `project`'s contract, not yet in `Projected`.
- `TileInput … order index splats list x0 y0 columns rows`: each listed splat `Stands` for its
  Gaussian (`index` gives each slot of the frame its Gaussian), and at each pixel of the tile the
  list's Gaussians are the picture's `order` with only Gaussians removed that are faint there
  (`Thins`).
- `draw_all` ensures `pixels`: for every scene, camera, order and index with `TileInput`, the
  tile's lanes satisfy `Light`: each pixel has a T and an L that end the spec's strict blend at
  ε = 1/1000 for the whole order (`Ends`: `facts`' `Shown … T L rest` with rest empty or
  `halt ε T`), its `left` lane within T/4096 + 2⁻⁴⁰ of T, and each colour lane `Channel`
  (within 1/1024 of L where L ≤ 2, above 3/2 where L > 2).
- `develop` ensures `pixels`: given `Light` for the tile at picture row `top + y0`, the
  camera's width and background, and a background with no channel below 0 (`Unsigned`), each
  byte it writes is one that the spec's `pixel` allows (`Developed`).

**`render`'s proof, as the stage contracts compose** (what is left is the per-stage work):

1. `declines` → `plain::render`: its `strict (1/1000000)` picture is a `strict (1/1000)` one
   (a lemma: `picture (strict a) ⊆ picture (strict b)` for a ≤ b, as ε is any up to the
   tolerance). The same for `wild` and `crowded`.
2. `Frame::project` (to state): the `Projected` of each chunk, composed by `each`'s `done`, plus
   an `index : slot → Gaussian` (rising within a chunk), `Stands` for each visible splat, and
   `Boxed`, `Counted`, `Spans` for `bin` and `sort`.
3. `bins::sort` gives `Sorts`; `gather` gives `Gathered`; the order of the picture is
   `gaussians_of index (slots of the sorted keys)`, and `Order (strict ε) ε scene camera order`
   follows from FACT order and the near plane.
4. `bins::bin` gives `Bins`; with FACT bins, a place that does not `meets` a tile is faint at
   all its pixels, so each tile's list gives `Thins`, hence `TileInput`.
5. `Frame::raster`: each row of tiles runs `draw_all` then `develop`; `each`'s `done` composes
   the rows' `Developed` into every pixel of the picture, which is `each (w·h) (pixel …)`, so
   `picture (strict (1 ÷ 1000))` with ε = 1/1000, ceiling 0.99.

What was missing for that chain: the `Frame` invariant that carries 2 → 3 → 4 → 5 (now stated,
below: `Sortable`, `Binnable`, `Drawable`), `Frame::project`'s contract, and the proofs of each
stage's `returns`. Nothing here was found false.

**Per FACT, the lemma it turns into** (to be stated in `fast/specs` beside `Tiles.antt`, or in
`facts` for the ones that are not fast's):

- *q-region*: for a splat whose stored w, iw, ic, s, x, y, reach are the f32 of the exact
  footprint (relative 2·10⁻⁷), `fq < reach → 1/255 − ε ≤ alpha` and `reach ≤ fq → alpha <
  1/255 + ε` (the last two parts of `Stands`), with `facts/specs/Footprint.antt` for det and
  q = (dx − s dy)²/w + dy²/c.
- *reach*: `ln` of `project` within 2·10⁻⁷ on [1, 256) after the power of 2 is taken out; so
  `real reach` within 4·10⁻⁷ of 2 ln(255 o), and `real fade` within 4.4·10⁻⁷·|ln o| + 2⁻²⁵ of
  ln(o)/8.
- *exp*: for y ∈ [−0.6927, 0], |P(y)⁸ − e^{8y}| ≤ 8.9·10⁻⁶ e^{8y} + 1.9·10⁻⁶, and the f32
  evaluation of P (Horner, 4 FMAs) then 3 squarings within 12 u of P(y)⁸.
- *rows*: on the fast path (|x − x0| + |s|·max|dy| < 256), each lane of `line` is within
  5·2⁻¹⁶ of x − x0 + s·dy and `base` within 4u(|fade| + dy²·ic/16) of fade − dy²·ic/16; so the
  lane's α within 1.1·10⁻⁴ of `fα`.
- *vectors*: a vector skipped by the f32 test (nearest lane's dx² ≥ span, or t ≤ 0) has every
  lane with fq ≥ reach(1 − 10⁻⁶), hence α < 1/255 + ε: a skip by `Faint`.
- *centre*: `exact_row` / `exact_row4` within half an ulp of R·pos + t (as plain's, from
  `facts/specs/Sums.antt`).
- *direction*: the computed Rᵀm/|Rᵀm| within 10⁻¹⁰ of the spec's direction, and so the colour
  within 20·4096·10⁻¹⁰ + the f32 rounding of the colour (≤ ε while |c| ≤ 16384): the colour
  parts of `Stands`.
- *bins*: for a place of `project`, `meets ranges p tx ty ≡ false` → every pixel centre of tile
  (tx, ty) has fq ≥ reach (the concavity of the extent in dy, the 0.001 px margin); this makes
  `Bins` into `Thins`.
- *order*: equal or rising f32 keys of two splats give depths with d₁ ≤ d₂ (1 + 2⁻²³ + 10⁻¹⁰), so
  `rules.before` of strict; with the stable sort, `Pairwise Before order`.
- *shares*: the lengths of the `take`n parts are the sums of `part` (structural; `part`'s new
  `ensures` is the base).
- *counts*: `project_all` ensures `counts.new[t] = counts.old[t] + #{its places that meet t}`;
  summed over chunks and workers, `Counted`.
- *stop*: a vector forgotten by `settle` has `left < STOP` in every lane, so T ≤ left (1 + 1.5·10⁻⁴)
  < 10⁻⁴ + ε: `halt ε T` of strict, which `Ends` takes.
- *sums*: with at most 2377 splats drawn at a pixel, the f32 `left` is within a relative
  1.4·10⁻⁴ of T and each channel within 4.3·10⁻⁴·L of L: `Light`'s bounds.
- *develop*: if v (the f32 of colour + left·bg) is within 0.0019 of the light, then
  ⌊255·clamp(v, 0, 1) + 1/2⌋ ∈ `develop ε light`; `Light` and `Unsigned` give that bound.
  (Superseded in the seventh part: they do not, since `Light` allows non-finite lanes and
  `Unsigned` no upper bound; see "`develop` is false as stated" there.)

### Round five, third part: the frame's invariants between the stages

`Frame` has no type invariant: what holds of its fields changes from stage to stage. So each
stage method carries it as a contract, stated in `specs/Stages.antt`, and `draw` passes it on:

| between | predicate | `ensures` on | `requires` on | at the call in `draw` |
|---|---|---|---|---|
| project → sort | `Sortable` | `Frame::project` (open) | `Frame::sort` | closed by `auto` |
| sort → bin | `Binnable` | `Frame::sort` (open) | `Frame::bin` | closed by `auto` |
| bin → raster | `crowded ≡ false → Drawable` | `Frame::bin` (open) | `Frame::raster` | closed by `auto` (after `if frame.crowded`) |

- `Sortable workers counts keys spare from places visible`: 1 to 16 workers; `visible` visible
  keys (`shown`) with room in the keys, spare keys and places; `Spans` over all the workers; each
  visible key's slot inside the found places; and each chunk's visible keys inside the keys
  (j·2048 + counts[j] ≤ length keys), which `bins::sort` now requires (`chunked`) and passes to
  its histogram closure for the first pass, with `visible ≤ length from` for the later ones;
  that closes 7 of `sort`'s and 5 of the closure's bound and overflow goals, and invariants on
  the runs' loops (one `Scatter` a worker) 3 more of `sort`'s (its `loop-pass`
  invariant also keeps the keys' and spare keys' lengths; the four j·2048 goals are answered in
  `proofs/Sort.antt` with `has_some` on `counts`).
- `Binnable workers ranges places visible columns rows`: 1 to 16 workers, columns·rows < 2³¹,
  visible ≤ length places, and `Boxed` and `Counted` over the first `visible` (sorted) places.
- `Drawable workers camera found starts list columns rows`: 1 to 16 workers; a camera of
  1..32768 by 1..32768 pixels (`Tame`'s bounds) in `columns` × `rows` tiles of 16 × 64;
  columns·rows < 2³¹; columns·rows + 1 starts, rising (between any two), each at most the list's
  length; each listed id inside `found`, and each listed splat `Finite`.
- `Frame::project` now also requires the camera's size (1..32768 each way), which `draw` gets
  from `Tame` by `auto`; it closes the 5 overflow goals on the tile counts.

What is proved at the calls, from these (by proof, in `proofs/Frame.antt`, not by reading):

- `bins::sort`'s `spans`, for both `parts = 1` and `parts = all`: `Frame::sort` now folds the
  workers' bounds into locals and writes worker 0 once (same work; the loop has the invariant
  that the locals bound every worker before i that found splats), and the answer shows that
  worker 0 of the slice `sort` is given covers each visible key: `LendsTo`, `set`, `at_take`.
- `gather`'s `slots`: each of the first `visible` sorted keys is a visible key (the `Perm` of
  `Sorts`, through `moves_to`), so its slot is inside the found places (`Sortable`).
- `bins::sort`'s `parts`, `visible`, `room`, the `..parts` and `..visible` slices, and
  `gather`'s sizes: by `auto` from `Sortable`.
- `bins::bin`'s `parts`, `size`, `boxed`, `counted` and the `..visible` slice: by `auto` from
  `Binnable`. So `Boxed` and `Counted` hold at the call **given** `Binnable`, which is
  `Frame::sort`'s stated, open `ensures`: proving that needs `Sortable` to carry the places'
  facts (each visible slot's place `Boxed`, and `Counted` over the visible places in slot
  order), then `Gathered` with the `Perm` of `Sorts` (the length of `listed` is the same for a
  permutation of the places: `listed_length` in `proofs/Frame.antt`, proved, not yet used).
- `Frame::raster`: from `Drawable` and new loop invariants (row numbers below `rows`, worker
  numbers below `threads`, each load ≤ k·2³³ after k rows dealt, the parts' count), 28 of its
  39 goals close; `loop-r`, the insertion sort's swap (`loop-m`) and the dealing loop
  (`loop-k-2`: `resize` of an empty vector gives `count` zeros, through `all_equal`, and a `set`
  keeps the bounds) are answered in `proofs/Frame.antt` (`Below`, `AtMost`, `pushed_below`,
  `set_below`, `set_at_most`, `zeros`). Open: the pixels' `take` (the rest's length is
  (height − 64 r)·width: a product the tactic does not do), 9 goals of the drawing closure (each
  part's rows need a `requires` on the closure saying ty < rows and the pixels' length), and the
  sum of the tiles' stats (u64; a count of lanes, which needs a bound per tile).
- `draw_all`'s `finite` now asks only for the splats that `list` names (all it reads), which
  `Drawable` gives.
- `threads::take` ensures the lengths of both parts (proved by `auto`), which closes 9 `take`
  goals in `project`, `gather` and `raster`.
- `Frame::project` requires that the per-slot buffers (`found`, `found_places`, `places`, `keys`,
  `spare`) have one length and that there is one list of ranges per worker; `Frame::new`
  ensures it (all empty), and `draw` gets it by `auto`. With invariants on its five loops (one
  ranges list a worker; the parts dealt; what is left of each buffer starts at chunk j,
  `length + min n (2048 j) ≡ n`), 10 of its 16 goals close. Open: 4 goals of the projecting
  closure (the same `each` limit as below), the sum of the chunks' counts, and `ready`.
- `gather`: an invariant on the pieces' loop (`length rest + visible·i/parts ≡ visible`) closes
  its `take` and `each` goals; its closure now requires `visible ≤ length sorted` and the slots
  (which `gather`'s `slots` gives), and caps `count` by the piece's length once a call
  (`count.min(places.len())`: the two are equal, `each` can't tell the closure so). Its three
  bound goals are closed (one answered in `proofs/Frame.antt`, `bit_and-two-pow-sub-one`). Open:
  `Gathered` only.

**What `each` should say next.** `each` requires the closure's precondition at every `w`, not
at `parts[i]`, so no closure can ask for something of its own part (the raster's rows and pixels'
lengths, the projecting chunks' lengths). Narrowing it to `get_elem? parts.old i ≡ Some w →
pre (i, w)` (and `each_from`'s to `pre (first + i, w)`) is the next step; it reaches the two
`join` closures (`at_take`, and `drop` for the high half) and every caller. Tried and backed
out (for lack of time, not because it failed): stated that way, `auto` leaves `each_from`'s
`work` and `join` preconditions (2, answerable as `done` is) and one goal in each caller whose
closure requires i < parts (`at_bound` on the piece), 156 goals against 151 at the time, before any closure
gains from it.

Goals after this part (`dev.sh`, whole crate): **114 in 15 functions** (227 at the start of
round five's second part, 212 before this third part).

| function | goals | what they need |
|---|---|---|
| `draw_all` | 43 | 24 NaN (a copy-loop invariant on `chunk`, then `RattleSep.Proofs.Ieee.Nan`'s `sub_finite`, `finite_mul_finite`, with range bounds for sums), 6 overflows, 5 f32→f64, 4 bounds, 2 float→int, `pixels` |
| `bins::bin` | 28 | 19 of its closure (`each`, above), the bands' `at` and `count` (5: a `loop-row` invariant), the list's `take`, the starts rising, `Bins` |
| `bins::sort` | 10 | the histograms' prefix sums (the sum, the runs' `take`), the scatter closure (6, `each`), `Sorts` (2) |
| `Frame::raster` | 11 | the pixels' `take`, 9 of the drawing closure (`each`, above), stats sum |
| sort's histogram closure | 2 | the digit (permutation across passes), the histogram's count |
| `Frame::project` | 6 | 4 of the closure (`each`), the counts' sum, `ready` |
| `scatter_runs`, `scatter` | 4, 3 | the digit's histogram bounds |
| `render`, `render_capped`, `gather`, `Frame::sort`, `Frame::bin`, `project_all`, `develop` | 1 each | their stated stage contract (`returns`) |

Proved this part: `Frame::sort`'s calls (`Spans` for both `parts`, `slots`), the merge-loop
invariant, `Frame::bin`'s call to `bins::bin` (all four clauses, from `Binnable`), `draw`'s
calls (all of `Sortable`, `Binnable`, `Drawable`, `buffers`, the camera's size, from the
callees' `ensures` and `Tame`), `threads::take`'s lengths, `Frame::new`'s `buffers`, the gather
closure, the loop invariants of `Frame::project` (5 loops), `Frame::raster` (9 loops),
`gather` (1), `bins::sort`'s runs (3) and pass (the keys' lengths), and `bins::bin`'s starts and
sums (3: one start a tile and one more, the u64 sum below 2³² + i·2³², which with `bin` now
requiring at most 16 workers closes 5 of its goals), and all of `Frame::probe` (the demo's debugging reader, which now requires
`crowded ≡ false`, `Drawable` and a pixel inside the tiles; its 15 goals close by `auto`).
Stated only: `Sortable` (`Frame::project`'s `ready`), `Binnable` (`Frame::sort`'s
`binnable`), `Drawable` (`Frame::bin`'s `drawable`), `Gathered`. Nothing found false.

A caution on the stated ones. They hold for the frames that `draw` builds, but each stage's
`ensures` needs facts that the previous predicate does not yet carry, so it cannot be proved
from its own `requires` until the chain is extended (by adding, not by weakening):
`Frame::sort`'s `binnable` needs `columns·rows < 2³¹` and the visible places' `Boxed` and
`Counted` facts in `Sortable`; `Frame::bin`'s `drawable` needs the camera's size, each visible
place's id inside `found`, and each such splat `Finite` in `Binnable`. A frame that satisfied
only `Binnable` with, say, a 40000-pixel camera would not give `Drawable`. Round six should
carry them: `project` knows all of them (its camera `requires`, `Projected`).

Timing. Same bytes as before these contract changes, except `Frame::sort`'s fold (a loop over
at most 16 workers, once a frame) and the gather closure's `min` (once a thread): gate 52/52 at
1 and 2 threads, `cex.py` 0 misses for fast and plain. A/B against the round-four build
(`abn.py`, alternating, CPUs 0–1), 5 rounds, round four / after `part` / final, total ms:
synth_small 4.96 / 4.89 / 4.94 (1 thread), 3.58 / 3.66 / 3.58 (2); bicycle 226.2 / 214.4 /
222.9 (1), 123.6 / 120.0 / 117.9 (2); synth_big 303.1 / 300.1 / 302.9 (1), 173.4 / 168.4 / 181.9
(2). That last one did not repeat: in 7 rounds of synth_big at 2 threads, once 167.4 against
178.1, then (round four against two copies of the final binary) 166.4 against 164.3 and 162.2,
with the two copies 1.3% apart. So the cost is within noise. An earlier reading of `sort` 4–5%
slower at 1 thread did not repeat either (39.0 / 38.4 / 38.1 ms above).

### Round five, fourth part: far needles (a bug, fixed)

**`fast::render` broke its contract on a tame scene**, without taking a fallback. The scene is
`cex.py`'s `far`, found by the proof of `plain`: a side-on needle (scale 2875) whose centre is
4.1·10⁷ pixels left of the picture and 2.7·10⁷ below, crossing it. At (48, 8) fast drew 8 (the
background) where 113–116 is allowed at 10⁻³, and at (49, 8) 8 where 46–48 is; plain gives 114
and 47. A search over that family (`proof-scratch/round9/fasttest.py fast 2`) missed in 9 of
its first 89 scenes, with centres 9.1·10⁶ to 1.7·10⁹ pixels off, and in 14 of the first 101.

Cause (diagnosed with `proof-scratch/round9/diag/sel.py`, rerun here on `far` at (48, 8);
confirmed in that changing only the choice of vectors removes every miss): `draw_all` chose the vectors a splat reaches from the f32 line
centre + s·dy, with `centre = f32(x − x0)` and `s`, `dy` in f32. With x − x0 and s·dy each about
4·10⁷ (f32 steps of 4), they cancel to a line off by pixels: −4.0 where the f64 line is −0.505,
so a vector inside the needle's 3.2-pixel half-width was dropped. The f64 route (`far ≥ 256`)
drew such rows correctly, but only the vectors the f32 choice had kept. FACT vectors claimed the
choice could only drop threshold lanes, leaning on FACT rows' bound, which holds only for
far < 256.

Fix (`raster.rt`): after the f32 choice, a splat with far ≥ 256 has its vectors chosen again by
`far_reached`, from each row's line in f64 rounded once (the line the far route draws with), and
the same spans. The common route's code is as it was; `far` is now worked out for every splat
before the masks rather than after, and `far_reached` is kept out of line and cold, since inline
it cost 5% of the raster stage. FACT rows and FACT vectors above now say what holds on each
route, including the upright needle (s ≈ 0, |dy| up to about 4·10⁹ with far < 256), where dy in
f32 loses its lane and the close line is off by up to 2·10⁻⁴ px, not 5·2⁻¹⁶ (α within 2.2·10⁻⁴,
still inside the budget).

The other f32 or far-sensitive steps, for centres up to about 4·10⁹ pixels off:

| place | safe? | why |
|---|---|---|
| `project`'s box (x ± hx, y ± hy, 0.001 px margin) | yes | f64; an f64 step at 4·10⁹ is 5·10⁻⁷ px. It uses the f64 reach; the lanes use the f32 one, and the sliver between has q ≥ the exact reach |
| `columns`, the tile columns of each row of tiles | yes | f64 from x, y, s; x + s·dr cancels to within a few f64 steps. `widest` is rounded to f32 (up to 240 px of dy at 4·10⁹, against a needle's rightmost point that is sharp in dy), but by the chord argument in FACT bins what that drops has q ≥ reach (1 − 2⁻²²) |
| `draw_all`'s rows, from `hy` in f32 | yes | a row left out has dy²·ic ≥ reach (1 − 2⁻²³), so q is at least that |
| `draw_all`'s t and span, from dy in f32 | yes | relative errors only: dy off by 2⁻²¹ of itself, t by 2⁻²⁰·reach; threshold lanes only |
| `draw_all`'s line on the close route | yes | far < 256 bounds both terms; 2·10⁻⁴ px at worst (FACT rows) |
| `draw_all`'s line for the choice of vectors, far route | **no, fixed** | the bug above |
| `draw_all`'s line, span and base on the far route | yes | f64 per row, rounded once in tile coordinates |
| `bins::bin` | yes | integer only (tile boxes and `columns` from `project`) |
| the keys | yes | the depth, not the position |

Checks: `cex.py` (the worktree's, with `far`) 0 misses for fast and plain, and main's `cex3` 0
for both; the family search, run on CPUs 0–1 against this build: 0 misses in all 101 scenes (57 of which draw something), including the 14 that missed; a second search
with the needle's tip in the picture (the case `widest` matters for; `fast-proof-scratch/ftip.py fast 1 100`, the same family with q at the picture within about 100 px of the tip): 0 misses in 91 scenes, 45 drawing something, 12 of those with the needle longer than 10⁷ px. Gate 52/52 at 1
and 2 threads; the 26 bench pictures are byte-identical to the build before the fix (no bench
splat takes the far route's new choice, as expected). A/B at 1 thread, 7 rounds, round four /
before the fix / after, ms: bicycle raster 123.3 / 122.7 / 126.1, total 217.7 / 214.5 / 220.5;
saint-germain raster 84.2 / 84.6 / 86.2, total 130.2 / 130.2 / 131.8. So the raster stage is
about 2.5% slower and the total about 1.3%. The cost is the `far` test, now made for every
splat a tile lists (before, only for those that reached a vector), and the call's place in the
loop; with `far_reached` inline it was 5–6% of the raster stage, and out of line but not `cold`
3%.

Goals: `far_reached` adds 7, all NaN (`x − x0`, `row + y0`, `s·dy`, the sums), the same family
as `draw_all`'s 24, which need the splat `Finite` with range bounds; its loops are proved
(`first ≤ row < 64`). The guard `row < 64` in its loop never cuts (rows are below 64), and
spares `draw_all` a float-to-integer requires.

### Round five, fifth part: `Tame`'s corners, and the sort stage proved

**Search at `Tame`'s corners: no miss.** `fast-proof-scratch/corners/` judges scenes exactly
through `fast::render`'s own path (the demo, which says when it hands a scene to
`plain::render`; no scene here did). `judge.py` projects with `oracle.spec_project` in
rationals, takes α by mpmath at 30 digits, and runs an interval search over everything the spec
allows: every order its `Before` allows (all permutations up to 5 splats), the near plane's
in-or-out within ε, skip or draw at 1/255 ± ε, the halt at T < 10⁻⁴ + ε, and a and colour each
±ε. It also checks `develop`'s byte rule. A pixel's ratio is |byte − exact| ÷ the distance to the
first byte not allowed, so 1 is a miss and about 1/3 is rounding. The judge finds `cex.py`'s
`far` scene: 48 misses against the build before the fix, 0 now. `families.py DEMO fast 1e-3
FAMILY --n N`:

| family | what | scenes | misses | worst ratio |
|---|---|---|---|---|
| near | depth 0.2 ± 6 f32 steps, by position, by camera shift, and one in front of another | 25 | 0 | 0.333 |
| ties | 2 or 3 splats at depths within ±5 f32 steps (inside and outside 2⁻²²), at z 0.75 to 4000, shuffled | 25 | 0 | 0.333 |
| alpha | the 0.99 cap; opacity at 1/255 ± 2000·64 steps, with colours 0, 1 and 1000; α near 1/255 by the falloff | 25 | 0 | 0.333 |
| layers | 8 to 120 layers, under a background of 100, 1000 or 4096, so T near 10⁻⁴ shows | 12 | 0 | 0.434 |
| sizes | 1×1, 17×65, 23×9, 100×3, 65×1, 1×70, 31×129, 15×63, 129×17; scale 0 at tile edges, scale up to 4096, splats just off the edges | 25 | 0 | 0.333 |
| cameras | fx or fy 65536 with the other at size/8; cx, cy ±65536; R and q off by up to 0.98/1024 | 24 | 0 | 0.333 |
| colours | SH degree 3, coefficients up to ±4096 cancelling to 0..300 (sh0 kept to ±4096); background 0, 0.5 and 4096 | 25 | 0 | 0.351 |

The widest margins (0.43, 0.35) are pixels whose allowed range is wide (a halt allowed, or a
colour near a byte boundary), not near misses. Plain at 10⁻⁶, 5 scenes each of sizes, cameras,
near, alpha, ties and colours and 4 of layers: 0 misses, worst 0.333. A second seed (`--seed 11`, 20 scenes a family, 16 for
cameras and 10 for layers): 126 scenes, 0 misses, 0 fallbacks, worst 0.457 (layers, a wide
allowed range again).

Upright needles, with |dy| ≥ 2²⁴ towards the 2.2·10⁻⁴ bound (FACT rows). A full render of these
is too large for the judge. Instead, `corners/upright.py` emulates the close route's f32 line on
a grid of s and dy (far < 256). Its worst line error is 4.92·10⁻⁵ px, 0.40 of 2⁻¹³, at
log₂|dy| = 24.07 with s ≈ 1.4·10⁻⁵, so α is within 5.5·10⁻⁵. The stated 2·10⁻⁴ px (α 2.2·10⁻⁴)
holds with room; it is loose by about 4. All 7 lanes are lost only from |dy| ≥ 2²⁷, where
far < 256 forces s ≤ 256/2²⁷.

**`Frame::sort` proved.** Its `binnable` is proved (`proofs/Binnable.antt`), so the whole
function is.

- `Sortable` now carries what `Binnable` needs. That is columns·rows < 2³¹, each visible key's
  found place `BoxedOne` (each place's box is inside its range list's tiles), and `Counted` over
  the found places at the visible keys' slots, in key order (`at_slots`). `Frame::project`'s
  `ready` (open) now states that.
- The proof goes like this. The places after `gather` are `at_slots from sorted`, by `Gathered`
  and extensionality. The sorted keys are a permutation of the visible keys, so each is a visible
  key: occurrence counts are kept by `Permᴰ`, and a positive count gives an index. `at_slots`
  carries the permutation across to the places, and `listed`'s length is the same for permuted
  places, so `Counted` moves across.
- The workers' counts are kept, which `bins::sort` now ensures (`counts`, `SameCounts`).
  `Frame::sort`'s fold sets worker 0 with its own counts.
- `self.new` is reached through `known.end-self`, a field at a time.

**`bins::sort`'s `counts` proved** (`proofs/Runs.antt`).

- `threads::take` now also ensures the two parts' contents and the prophecy: `result.old ≡ take
  len rest.old.old`, `rest.new.old ≡ drop len rest.old.old`, and `rest.old.new ≡ result.new ++
  rest.new.new`. `auto` proves these from `split_at_mut`.
- Both `each` closures in `sort` now state `counts`. The histogram closure keeps the worker's
  counts. The scatter closure keeps the run's worker prophecy and its counts. That needs the
  scatter closure to have a contract, so it now also requires mask < 4096, shift < 32 and
  `chunked`, as the histogram closure does. Its goals are the same 6 as the `each` requires goals
  it had before.
- The runs loops (`loop-ws`, `loop-d-2`, `loop-i-2`) keep two facts. The workers' prophecy is
  `news runs ++ ws.new`, the runs' workers as they will be given back. The original workers have
  the same counts as `olds runs ++ ws.old`.
- `drop(runs)` gives each run's worker `new ≡ old`, so after the scatter the workers are `olds`
  of the runs. `loop-pass` keeps `SameCounts` of the original workers for both `parts`.

**`draw_all`'s ids.** `draw_all` now requires `ids` (each listed id < length splats), which
closes its two `splats[list[..]]` bounds goals.

**Closure goals about captured state** (`proofs/Draw.antt`). An `each` requires goal on an
uncontracted closure is a `Lift` over the closure's context at that point (`record { lower = λ
before. … }`). It is answerable when what it asks is about what the closure captured rather than
its own part.

- `Frame::raster`'s drawing closure: `draw_all`'s `ids` and `finite`. The tile's list is
  `between list starts[t] starts[t+1]` of the frame's list, so its k-th id is the list's
  (starts[t] + k)-th (`get_drop`, `get_take`, `in_part`), and `Drawable` gives both.
- `bins::bin`'s closure: the range list's index (`at / 2²⁸ < length ranges`) and the row's
  start (`at & (2²⁸ − 1) ≤ length row`). The branch has x0 ≠ x1 and y0 ≠ y1, so `Boxed` gives
  the row at ty = y0.
- `bins::bin`'s own band goals (`proofs/Bands.antt`, 7). The bands loop, its row loop and the
  lending loop keep `Banded`: each worker banded so far has at ≤ rows and count ≤ rows. The
  lending loop keeps it for the workers left to lend, through `take`'s new `back`. The starts
  loop keeps `Rising` (starts[a] ≤ starts[b] for a ≤ b < t) and `Below` (each ≤ the running
  sum). Setting starts[tiles] = sum makes all tiles + 1 rise, which the band loops carry. So
  r0·columns and max(r1, r0)·columns are at most columns·rows < 2³¹ (`mul-le-mul_right`), are
  inside `starts`, whose length is tiles + 1 through the `set`, and the band's first start is at
  most its last.
- `take`'s length for the band's output (`last − first ≤ length rest`) is now proved too. The
  bands loop and its row loop keep `Chained` (worker j+1's `at` is worker j's `count`, and each
  `at ≤ count`) and `Started` (worker 0's `at` is 0, and the last banded worker's `count` is
  `row`). The starts loops keep starts[0] = 0, and setting starts[tiles] gives `Ends`
  (starts[0] = 0, starts[tiles] = total). The lending loop keeps the chain for the workers left
  and that the run left of `list` is exactly what the bands left need: `length rest + starts[at
  of the next worker · columns] ≡ total`. `take`'s `lengths` moves that on to the next worker,
  whose `at` is this one's `count`. So the band's last start is at most starts[tiles] = total.
  The `init`s and the row loop's `preserved` go through `auto`.
- `Frame::raster`'s `take` of a row of tiles' pixels, the same way. Its dealing loop keeps
  `length rest + r·64·width ≡ height·width` while r < rows (`auto` proves `init` and
  `preserved`). `Drawable` gives rows = ⌈height / 64⌉, so r·64 < height, and the row's
  (min((r+1)·64, height) − r·64)·width is at most (height − r·64)·width (`add-mul`,
  `mul-le-mul_right`).
- Still open of this kind: `bins::bin`'s `ty − y0` and `rows[ty − y0]`. They need `y0 ≤ ty ≤ y1`
  across the closure's `ty` loop, and an uncontracted closure's loops have invariant ⊤. The rest
  of these closures' goals are about their part (the band's rows, the drawing rows' `ty`), so
  they wait for `each` to be narrowed.

**`draw_all`'s chunk** (`proofs/Draw.antt`). Every loop of `draw_all` carries `Keeps`: the copied
splats are `Finite`, 128 of them, with next ≤ filled ≤ 128, i + filled ≤ len + next, and filled a
multiple of 32 unless at the end. The copy loop's `init` and `preserved` are answered with
`all_set` and `all_replicate`. That is the first half of what its 24 NaN goals need.

What blocks the NaN goals (`draw_all` 23, `far_reached` 7). Each is "this f32 or f64 operation is
not NaN". It needs the splat's fields finite (now carried in `chunk`) and bounds on their
magnitudes: |x| < 2³⁴ in pixels, s up to about 2⁹⁰, and w finite as f32. It also needs lemmas
that u32 → f64, f32 → f64 and f64 → u32 conversions keep finiteness and bounds. There are none
in the library or `facts/`, and `RattleSep.Proofs.Ieee.Nan`'s lemmas take finiteness as given.
`draw_all`'s float-to-integer casts and row overflows (`first + 8 j`, `last ≤ 63`) need the same
conversion lemmas, through `top`, `bottom` and `last_row`.

What is open in the stage chain, and why:

- `Frame::project`'s `ready`, `gather`'s `Gathered`, and through them `Frame::bin`'s `drawable`.
  The pieces and parts are `Vec`s of `&mut` borrows that `each` fills. Proving them is the same
  shape as `bins::sort`'s runs above (prophecy lists, `drop` resolving them). But each closure
  also has to say what it wrote at its own part, which needs `each` narrowed to `parts[i]`
  ("What `each` should say next", above). `Gathered` also needs a lemma for indexing a
  concatenation of pieces whose lengths are `part`'s quotients.
- `Frame::bin`'s `drawable` also needs `bins::bin` to ensure the starts' length, order and bound
  (only `Bins` is stated). It also needs `Binnable` to carry the camera's size and the places'
  ids and finiteness, which `Sortable` would have to carry first.

Goals after this part (`dev.sh`, whole crate): **103** `goal` lines (102 by `classify.py`,
which leaves out a local named `goal` in `bins::bin`), against 122 at the start of this part.
All the `fast/src` changes in this part are contracts
(`requires`, `ensures`, closure contracts), and the demo binary is byte-identical to this part's
starting build (`cmp`), so no gate, `cex.py` or A/B rerun was needed.

| function | goals | change |
|---|---|---|
| `draw_all` | 37 | −6 (chunk invariant 4, ids 2) |
| `bins::bin` | 18 | −10 (its closure's range index and row start, the 7 band goals, `take`'s length) |
| `Frame::raster` | 9 | −2 (`ids` at the call, new, and `finite`, both answered from `Drawable`; the pixels' `take`) |
| `far_reached` | 7 | |
| `Frame::project` | 6 | |
| sort's scatter closure | 6 | was 6 `each` requires goals in `sort` |
| `bins::sort` | 4 | −6 (those 6) +0 (`counts` stated and proved; loop goals all answered) |
| `scatter_runs`, `scatter`, sort's histogram closure | 4, 3, 2 | |
| `render`, `render_capped`, `gather`, `Frame::bin`, `project_all`, `develop` | 1 each | |
| `Frame::sort` | 0 | −1 (`binnable`) |

### Round five, sixth part: no NaN in `draw_all`, and `each` narrowed to a part

**Float lemmas** (`facts/specs/Nans.antt`, new, registered in `facts/specs/Lib.antt`). They are
stated for any format where that is free:

- `finite_no_nan`.
- `add_finite_left/right`, `sub_finite_left/right`: a finite operand and one that isn't a NaN
  give no NaN.
- `mul_finite`: finite factors give no NaN.
- `greatest_no_nan` and `least_no_nan`: `f64::max`/`min` (`Plain.greatest`/`least`) of anything
  and a non-NaN.
- `of_nat_finite`: a whole number up to 2⁵³ (a u32 among them) converts to a finite f64.
  `of_nat_within` gives it within its own size.
- f32 → f64 needs no lemma: the cast is exact, its result is the operand, and its `Defined` is
  `NotNan`.
- `centre_finite`, `dy_finite`, `square_finite`, `base_finite`, `span_finite`: `draw_all`'s
  sums and products of sized operands stay finite. Each is one call of the ray tracer's rounding
  checker (`Rattle.lemmas.specs.Estimate`, sizes up to 2¹²¹), from `Within` bounds.
- **Not done: f64 → u32.** A cast needs its operand whole and in range. The library has
  `floor_whole` and `nearest_whole` (|x| ≤ 2⁵²) but no lemma for `ceil` (`to_whole
  toward_positive`). That is what `cast-first` and `cast-first-2` (`top`, `bottom`) wait on.

**`Finite` now carries `Sized`.** A splat's x and y are within 2⁴⁰, and ic and reach within 2¹⁶
(`specs/Stages.antt`). `Sized` is a plain (not unfolded) definition with a projection lemma
`sizes`, because unfolding `Within` inside `Finite` stopped `grind` on two of `draw_all`'s loop
goals. For a tame scene the bounds hold with room: the centre is within about 2³⁶, 1/c < 4 and
|reach| < 2⁸. **This is an obligation on `project_all`'s `Projected`**, which is open.

**`draw_all` and `far_reached`** (`proofs/Nan.antt`). `round32` ensures that it keeps a
non-NaN. `far_reached` requires its splat `Finite` and fx0, fy0 within 2³³. Every NaN goal of
both is answered: the chunk's splat is `Finite` through the chunk invariant, its sizes through
`Sized`, and the lemmas above do the arithmetic. `far_reached` has no goal left. `draw_all` has
12: the 2 `pixels`, the 2 casts above, 6 overflows of the row arithmetic (`last ≤ 63` through
the casts), and `mul-far`/`add-far`, which need `top` and `bottom` finite and sized (the same
`ceil` lemma, or a bound on hy).

**`each` narrowed** (`src/threads.rt`). The work need only be able to start on its own part:

    requires { (i : ℕ) (a : W) → get_elem? parts.old i ≡ Some a → (w : _) → w.old ≡ a
        → F-Fn.pre work.now (i, w) }

Before, it was for every i < length parts and every w. `each_from` and the join's closures say
the same with `first + i`. Their goals are proved in `proofs/Threads.antt`: part 0 for one part,
and for two halves `split_at_mut`'s halves are the whole's parts at i and `middle + i`. The
four answers that were already there (`Frame::raster`'s `ids`/`finite`, `bins::bin`'s range
index and row start) take the two new binders. `gather`'s, `bins::sort`'s and
`Frame::project`'s new `each-requires` goals take i below the part count from `at_bound`.

**A closure says what it wrote to its own part: `Frame::project`** (`proofs/Project.antt`).

- The closure requires `i < 16` and `Dealt part.old.chunks gaussians.now`: each chunk is at most
  2048 slots and inside the scene from index·2048. Its 4 index and overflow goals and the
  `count as u32` cast go through `auto`.
- It ensures `Wrote part.old.chunks part.new.chunks`. Chunk k of the part it ends with has the
  same count prophecy (`count.new`) as chunk k of the part it was given, and its count (`old`)
  is at most 2048, by `Projected`'s `count ≤ n`. Its row loop keeps `Dealt` and, chunk by
  chunk, "projected" for k below the loop's k and "untouched" for the rest.
- The dealing loops keep `Dealt` for every part (`loop-i`, `loop-j`). `loop-j` also keeps where
  each count comes from: element j of the counts' prophecy (`found_counts[..]`'s `new`) is, for
  j below the loop's j, the `count.new` of some dealt chunk (`Owed`). For the rest it is the
  remaining slice's element j − j₀, by `take`'s `writes_back`.
- After `each` and `drop(parts)`, every count is at most 2048. Its chunk's `Wrote` gives a
  chunk of the final part with the same prophecy and an `old` of at most 2048, and the drop
  ends that `&mut` (`new ≡ old`). So `visible += count` cannot overflow: `loop-j-2` keeps
  visible ≤ j·2048. That closes `overflow_add-visible`.

**What the prover was missing, and the change to `Projecting`.** A derived `Drop` shows a
field's drop only for a `&mut` field or a field whose type reaches a type parameter
(`compiler/proving/statements/src/data/drops.rt`, `show` and `shows_a_bound`). So dropping
`Projecting { worker, ranges, chunks: Vec<Chunk> }` showed the worker's and the ranges' `&mut`s
ending, but not the chunks'. A 20-line crate shows this (`fast-proof-scratch/scratch_drop/`). It
has the same `Vec<Inner>`, with `Inner { count: &mut u32 }`, dropped three ways:

- directly: the drop shows each element's `count.new ≡ count.old`;
- as the field of a `#[derive(Drop)] struct Outer<'a> { inner: Vec<Inner<'a>> }`: the drop
  shows `Unit`;
- as the field of `#[derive(Drop)] struct Generic<C> { inner: Vec<C> }`: the same as directly.

The fix in the compiler would be for `shows_a_bound` to follow a named type whose own derived
drop shows fields. Here `Projecting` instead takes its chunk type as a parameter,
`Projecting<'a, C>`, always `Chunk`. This is a change of type only, but the binary changes, so
it was checked as a code change. Byte comparisons: `fast-proof-scratch/demo.s7mainpre` (main at
80c62eac0 with this part's contracts, `Projecting` not generic) against `demo.s7final` (the same
with `Projecting<'a, C>`) differ from byte 25 (the ELF entry point), same size; both are copies
of `bazel-bin/examples/splats/demo/demo`. Checks on `demo.s7final`: gate 52/52 at 1 and 2 threads
(CPUs 0–1, exit 0); `cex.py check … fast` and `… plain` 0 misses each.

A/B at 1 thread (`abn.py`, cameras 0 and 1, lower median per stage, ms), three runs; the first
two compared builds of the tree before the merge of 80c62eac0 (`s7pre`, `s7gen`):

| run | scene | round three | before | `Projecting<'a, C>` |
|---|---|---|---|---|
| 1 (7 rounds) | bicycle | 210.2 | 214.0 | 212.5 |
| 1 | synth_big | 300.4 | 297.0 | 307.4 |
| 2 (9 rounds) | bicycle | 212.6 | 217.4 | 217.7 |
| 2 | synth_big | 294.2 | 302.1 | 309.3 |
| 3 (9 rounds, on 80c62eac0) | bicycle | 211.8 | 221.1 | 218.8 |
| 3 | synth_big | 312.5 | 304.1 | 318.1 |

bicycle is the same (−1.1 to +0.2 %). synth_big is slower in all three runs, by 2.4 to 4.6 %, and
that is above the 2 % that needs a reason. The slowdown is spread over stages whose code the
change does not touch (sort and raster as much as project), so it looks like code placement
rather than work. Round three's build itself moves by 6 % on synth_big between runs. It is
still a cost that was measured and not explained. Undoing it means `Projecting` not generic
again and losing `overflow_add-visible` (the `Owed` chain stays sound but has no drop fact to
end on).

**`Frame::raster`'s drawing closure, the same way** (`proofs/Raster.antt`). It now has a
contract: it requires what `Drawable` says of the frame, restated over what it captured
(`frame`: the column count, the picture's size, the starts' length; `starts`: rising and inside
the list; `ids`; `finite`), and `rows`: each row of tiles its part holds is above the picture's
bottom (ty·64 < height) and has (min((ty+1)·64, height) − ty·64)·width pixels. Its row loop
keeps each row's index and length against the part it was given. The dealing loops
(`loop-workers`, `loop-r-3`) keep `RowsFit` for every part. With those, `auto` proves the
closure's 11 arithmetic and index goals and the `each` requires at the call. `ids` and `finite`
moved from `Draw.antt` (lifted `each` goals) into the closure, with the same `in_part`. The
change in `src` is a closure contract only.

What `Frame::project` still lacks is `ready` (`Sortable`). The counts are now reachable. But
`Sortable` asks much more of the parts: `Spans` (the workers' low and high bound the visible
keys), the places `BoxedOne` and `Counted`, and the keys' slots. `project_all` would have to
ensure all of that of its chunk (it ensures only `Projected`), and each closure would have to
carry it out through `Wrote` the same way as the counts.

**`bins::bin`'s binning closure** (`proofs/Bands.antt`). The same treatment as `Frame::raster`'s.
Its contract, over what it captured:

- `fits`: the band's first and last rows are below 2³², its last row times the columns is at
  most the length of its worker's counts, both rows times the columns are below 2³², and the
  last below the starts' length.
- `starts`: every start of a tile in the band is at least the band's `first`.
- `boxed`: the places are `Boxed` for some row count.

Each of its six loops keeps its worker's counts at least r1·columns long; the tile loop keeps
t ≥ its first tile, and the second row loop ty ≥ its first row. `auto` then proves the casts,
the starts' index, `starts[t] − first` and the first three counts' indices. `Bands.antt`
answers the rest by hand: the ranges' index and slice start (moved from `Draw.antt`), the row
index, and the fourth and fifth counts' indices (the column is at most the range's last, which
`BoxedOne` puts at most x1 < columns).

At the call, `loop-ws` now also keeps, for each band, its worker's counts at least
columns·rows long (from `Counted`, through `loop-i-2` and `loop-row` as `Long`), and `first`
the start of its first tile. The change in `src` is a closure contract only.

What is left in the closure is the counting argument. `out[slot]` and `slot + 1` need each
tile's count to stay below the next tile's start: the band's places that meet the tile are no
more than `Counted` counted.

**`bins::sort`'s scatter closure** (`proofs/Sort.antt`, `proofs/Runs.antt`). The histogram
closure now also ensures `parted`: the worker's `at + count` is at most the chunk count (first
pass) or `visible` (later passes). `auto` proves it from `part`'s `within`. The lending loops
(`loop-ws`, `loop-d-2`, `loop-i-2`) keep that for every run's worker (`Parted`, over `olds`).
`loop-ws`'s start takes it from `each`'s `done`. The scatter closure requires it, with
`length from` in place of `visible`, which it does not capture. Its 6 goals are closed: 4 by
`auto`, and the two `j·2048` overflows as in the histogram closure. Its `each` requires is
`grind` with the run's `Parted`.

**`gather`'s `Gathered`** (`proofs/Frame.antt`). This is the same prophecy chain as the counts
in `Frame::project`, and it is now closed.

- The closure requires `sized`: its piece is `part`'s run, `visible·(i+1)/parts − visible·i/parts`
  long. So `count.min(places.len())` is the whole piece.
- It ensures `wrote`: its piece's prophecy is unchanged, and place k of the piece it ends with
  is `from[sorted[start + k] % 2³²]`. Its loop keeps that for k below the loop's k.
- The cutting loop keeps each piece's length, and where each output place will come from
  (`Placed`): below the cut, from piece p at k − p's start; above it, from what is left.
- After `each` and `drop(pieces)` (`new ≡ old` for each piece), output place k is where the
  closure put it.

All `src` changes in this part since `demo.s7final` are closure contracts.
`bazel-bin/examples/splats/demo/demo`, built after them, is byte-identical (`cmp`) to
`fast-proof-scratch/demo.s7final`, the binary gated above. The end-of-round gate and `cex.py`
(fast and plain) were run again on that copy (`demo.s12`): the gate passed 52/52 scenes within 1
level of the oracle (exit 0), and `cex.py check` found 0 misses for fast and 0 for plain. A
build after the last contract change below (`scatter_runs`'s `digits`) was again `cmp`-identical
to `demo.s7final`, and so was one after the rows' casts below (proofs, facts and one loop
invariant; no source change): `bazel-bin/examples/splats/demo/demo` against
`fast-proof-scratch/demo.s7final`.

**`runs[digit]`** in `scatter_runs` and the scatter closure. `scatter_runs` requires `digits`
(`mask < runs.len()`), and the scatter closure requires it of its run's `runs`. The lending loops
keep each run's `runs` length (0 at the start, `d` after the zeroing loop, `d + 1` once filled),
and the closure's `j` loop keeps `mask < runs.len()`. So the digit, `key >> shift & mask`, is in
bounds.

**The rows' casts** (`facts/specs/Nans.antt`, `proofs/Nan.antt`). `top as u32` and the rows
loop are closed by order facts, not by sizes:

- `le_trans` chains float comparisons (as `lt_of_lt_of_le` does in the library), and
  `least_le` gives `floor(w).min(L) ≤ L`. So `top ≤ bottom ≤ last_row`.
- `top_whole`: `ceil(z).max(0.0)`, at most a whole r below 2^53, is `round(n)` for a whole
  n ≤ r. The NaN, −∞ and negative cases give `+0.0` through `max`; +∞ can't be at most r;
  a positive z gives `round(⌈z⌉)`. A ceiling above 2^53 still rounds to at least 2^53
  (`round_mono`), so `wholes_le` needs no size of z. `whole_cast` then gives `as`'s `whole`
  test and the value.
- `first_le`/`last_le`: `top as u32` and `bottom as u32` are at most `rows − 1` (a negative
  float, a NaN or −∞ casts to 0). With `rows ≤ 64` and a new `loop-first` invariant
  `8 j ≤ last + 8`, the rows loop's `8 j`, `first + 8 j` and the shift `<< (first + 8 j)` are
  in range, and so is `lines[8 j..]`.
- `rows_within`: top and bottom are within 2^33 (`between_within`: between two floats of a size,
  through `le_true`), so `top − (y − fy0)` and `bottom − (y − fy0)` are finite and `far` is
  no NaN (`far_finite`).
- `below`'s `2^(last + 1) − 1` doesn't wrap under `last < 63` (`pow-lt`).

`bottom as u32` (`cast-first-2`) is **not provable as things stand**. `as` from a float is exact
only for a `whole` float, and `whole` excludes −0.0. `bottom = floor(y + hy − fy0).min(last_row)`
is −0.0 when `y` and `hy` are both −0.0 and `y0 = 0`: (−0) + (−0) = −0, −0 − (+0) = −0,
`floor(−0) = −0`, and `−0 < last_row` picks it. Then `top` is +0.0, and `top <= bottom` holds.
`Finite` says nothing of `hy`'s sign, and `hy = sqrt(c·reach)` is −0.0 if `c·reach` is. The
binary never makes such a splat: c ≥ 0.3, and `reach = 2 ln(255 o)` is +0.0 at 255 o = 1 (our
`ln` gives +0 · ln 2 + (+0) · series there) and negative, giving a NaN `hy`, below it. So the gap
is in what is stated, not in what runs. The way out is either a fact in `Finite` that `hy` isn't negative (`is_sign_negative hy ≡ false`, which
`project` would have to show), or a source change: `.max(0.0)` after the `min`, which changes
only −0.0 to +0.0. That would need the gate and the A/B, so it is left for a decision.
(Done in the seventh part, below, with `.max(0.0)`.)

`overflow_sub-r` (`row - first`) needs a bit-level invariant: the bits of `reached[v]` below
`first` are clear. That has to hold through the `|=` of `hit << (first + 8 j)`, through
`far_reached` (which would need its own `ensures`), and through the `&= below & live` and
`m &= m − 1` steps. (Done in the seventh part, below.)

Goals after this part (`dev.sh`, whole crate): **29** `goal` lines, against 103 at the start of
this part.

| function | goals | change |
|---|---|---|
| `draw_all` | 4 | −33 (23 NaN, `pixels`-free arithmetic through `Sized`; the rows' casts and loop); left: `cast-first-2` (−0.0), `overflow_sub-r` (bits), 2 `pixels` |
| `bins::bin` | 5 | −13: 4 counting (`out[slot]`, `slot + 1`, twice) and `stage` are left |
| `bins::sort` | 4 | (`take`, `sum`: counting; 2 `stage`) |
| `scatter_runs`, `scatter` | 3, 3 | −1 (`runs[digit]`, from `digits`); left: the key's top half ≥ base, counting |
| sort's histogram closure | 2 | (the key's top half ≥ base; counting) |
| sort's scatter closure | 0 | −6 |
| `Frame::raster` | 1 | −8 (`overflow_add-stats` is left: the workers' tile stats need a bound) |
| `Frame::project` | 1 | −5 (`ready` is left) |
| `gather` | 0 | −1 |
| `far_reached` | 0 | −7 |
| `render`, `render_capped`, `Frame::bin`, `project_all`, `develop` | 1 each | |

`Frame::bin`'s `drawable` cannot come from what it has. `Binnable` says nothing of the camera,
and `Bins` gives neither the starts' exact length nor that they rise, nor that the listed ids
are finite splats. So it needs `bin` to ensure more, and `Frame::sort` to carry the camera's
size through `Binnable`.

### Round five, seventh part: the plumbing goals, and `develop` found false

**`bottom as u32` (`cast-first-2`): `.max(0.0)`.** The proof route was judged to be clearly more
than an hour. That route puts "hy is not −0.0" (or y + hy − fy0 ≠ −0) into `Finite` and has
`project` prove it. But `Finite` comes only from `project_all`'s `stage` ensures, which is open:
`project_all` is the large f64x4 code and has no proof yet. The fact would also need IEEE
sign-of-zero lemmas for add and sub and a no-underflow lemma for rounding, and the library has
neither. In the binary, every kept lane has 255·o > 1, so reach > 0, c ≥ 0.3 and hy > 0. So the
source changed instead, in `draw_all`:

    let bottom = (splat.y + hy - fy0).floor().min(last_row).max(0.0);

This turns a −0.0 into +0.0, and also any negative `bottom` into 0: a listed splat that lies
wholly above the tile then passes `top <= bottom` with top = bottom = 0 and is tested on row 0
instead of being skipped. The per-pixel `fq < reach` mask still decides what it draws, and the
gate's pictures are byte-identical. No proof step relies on a skipped splat having
bottom < top: the proofs read only the taken branch (`top ≤ bottom`, both whole, at most the
last row). `facts/specs/Nans.antt` gains `value_le_in`, `bottom_le`,
`floor_whole` and `bottom_whole`: `floor(w).min(L).max(+0)`, for L a whole r below 2⁵³, is
`round(n)` for a whole n ≤ r. `rows_within`, `first_le` and `last_le` take the extra `max`.
`cast-first-2` is proved in `proofs/Nan.antt`. `loop-first-init` now needs an explicit proof:
the new invariant below holds of `[0; 2]` (`low_zeros`).

**`row - first` (`overflow_sub-r`): the bits below `first`** (`proofs/Reached.antt`, new).
`Low f words` (`proofs/Invariants.antt`) says that every word has its bits below f clear
(w % 2^f ≡ 0). `draw_all`'s loops `loop-first`, `loop-v-2` and `loop-v-3` keep
`Low first reached`, and `loop-m` keeps `m % 2^first ≡ 0`. `far_reached` gets a contract-only
`ensures low` with the same statement, and its loops keep it. The lemmas:

- `low_or` (the `|=` of `hit << (first + 8 j)`, with `low_shifted`: h·2^s cut to 64 bits has
  no bit below f ≤ s);
- `low_and` / `low_and_is` (`&= below & live`, and `m &= m − 1`);
- `low_set` (a store);
- `row_above`: a nonzero m with no bit below f has `trailing_zeros` ≥ f (`TrailingZeros`'
  `below_one`).

They rest on `native.Bits`' `test_bit` lemmas (`test_bit-bit_or`, `-bit_and`, `-mod-two-pow`,
`-mul-two-pow`, `eq_of_test_bit-eq`).

**`Frame::raster`'s stats: `wrapping_add`.** The stats sum in `Frame::raster` is now
`self.stats[j].wrapping_add(...)`. The stats are measurements only: `COUNT` is a `const false`,
so they stay 0 in this build. A sum past 2⁶⁴ should wrap, not stop the frame. This closes
`overflow_add-stats`; no bound on the workers' stats is needed.

**`bins::sort` with no visible keys** (`proofs/Sort.antt`). It returns `false` with nothing
written. The visible keys are then `[]` (length 0, `nil_of_length`), and `take 0` of the keys
is `[]`: `Perm.rfl` and an empty `Rising`. This closes `returns-then-visible-eq0-clause-stage`.

**Checks of the source changes.** The `.max(0.0)` build is `fast-proof-scratch/demo.t1`; it is
also the `far_reached` contract build, which has the same bytes. `demo.t2` adds `wrapping_add`.

- Gate, CPUs 0–1, 1 and 2 threads: 52/52 within 1 level of the oracle, exit 0, for both.
  `t2`'s 52 pictures are byte-identical to `t1`'s, and `t1`'s to those of the build before.
- `cex.py check`: 0 misses for fast and 0 for plain, for both.
- A/B at 1 thread (`abn.py`, 7 rounds, cameras 0 and 1, lower median per stage, ms):

| scene | stage | `demo.s7final` | `t1` (`.max`) | `t2` (+ `wrapping_add`) |
|---|---|---|---|---|
| synth_big | total (run 1) | 298.56 | 297.37 | |
| bicycle | total (run 1) | 215.19 | 215.19 | |
| synth_big | raster (run 2) | 130.71 | 129.30 | 128.44 |
| synth_big | total (run 2) | 311.47 | 307.74 | 301.70 |
| bicycle | raster (run 2) | 127.02 | 125.86 | 126.89 |
| bicycle | total (run 2) | 218.88 | 216.56 | 218.67 |

  No change beyond noise.

**What is left of A–C, and why** (each is one argument, not arithmetic):

- `bins::bin`'s closure (`out[slot]`, `slot + 1`, twice): the band's walk over the places must
  meet tile t no more often than `Counted` counted, so each tile's cursor stays below the next
  start. That is the counting half of `Bins`, i.e. the same induction as `bin`'s `stage`.
- `scatter`, `scatter_runs`, the histogram closure (`overflow_add-next`/`-histogram`,
  `in_bounds-to`, `in_bounds-runs-2`, `bins::sort`'s `take` and `sum`): a digit's count is
  exactly the number of keys with that digit, and the counts over all workers sum to
  `visible ≤ length to`. The closures would have to ensure the histogram they built, and
  `sort` sum them. `sum < 2³²` also needs `visible < 2³²`. `sort`'s requires imply it only
  through `length keys`, below 2⁶³, so the closure needs a bound carried in from `Sortable`.
  That is `Frame::sort`'s `requires`, not a public one. `sort`'s `requires` allow
  visible = 2³² (2²¹ full chunks); with one worker and all keys equal, one u32 histogram entry
  then reaches 2³², so the u32 counts (`overflow_add-histogram`, `-sum`, `-next`) cannot be
  proved from `sort`'s `requires` as they stand. No run comes near it (Tame bounds the Gaussians
  below 2³², and so the visible splats), so there is no scene witness. The repair, for a
  decision: `Sortable` (and so `bins::sort`) also says visible < 2³², which `Frame::project`'s
  open `ready` then has to show from Tame.
- `overflow_sub-digit` (key ≥ base·2³², three functions): in the first pass the keys are the
  visible ones and `Spans` gives low ≤ their top half. In later passes the keys are a
  permutation of those, which is the `stage` argument.
- `bins::sort`'s and `bins::bin`'s `stage`: the radix sort's permutation and stability, and the
  tiles' lists. They are multi-hour inductions with no float in them.
- **`bins::sort`'s `stage` is false as stated.** `Sorts` asks for `Rising` over the whole u64
  keys, but the sort orders only by the top 32 bits (`top − base`, digit by digit) and keeps
  the input order among equal tops. Nothing in `sort`'s `requires` says the input's slots (the
  low 32 bits) rise. Witness: one worker (found, low = high = 5), counts = [2],
  keys = [5·2³² + 1, 5·2³² + 0], spare of length 2, visible = 2. All five `requires` hold. Then
  span = 0, bits = 0, one pass with mask 0 (all keys digit 0), and the stable scatter copies
  the keys in order into `spare`. `sort` returns `true`, and `take 2 spare` = [5·2³² + 1,
  5·2³²] is not `Rising`. No scene can reach it: `Projected` puts slot first + k at the k-th
  key, so the visible keys' slots rise (the comment on `Sorts` relies on this). Repair, for a
  decision: `bins::sort` (and so `Sortable`) also requires that the visible keys' slots rise
  strictly, `slot a < slot b` for consecutive keys of `shown 0 counts keys`. `Frame::project`'s
  open `ready` would then show it from `Projected`.
- **`bins::bin`'s `stage` is false as stated.** For a place more than one tile wide and high,
  `bin` walks tx from `range & 0xffff` to `range >> 16` without meeting it with `x0`, while
  `meets` asks x0 ≤ tx too. `BoxedOne` bounds the range only above (`range / 2¹⁶ ≤ x1`).
  Witness: 3 by 2 tiles, one worker, places [Q, P]. Q is the single tile (1, 0). P has
  x0 = 1, x1 = 2, y0 = 0, y1 = 1, and its ranges rows are [0 | 2 << 16, 1 | 2 << 16]: row 0
  starts at column 0, left of its box. `Boxed`, `Counted` (worker counts = the `listed`
  lengths: tile (1, 0) has [Q, P], tiles (2, 0), (1, 1) and (2, 1) have [P], the rest []) and
  the size hold. Then starts = [0, 0, 2, 3, 3, 4, 5]. Q writes out[0] = Q. P writes tile
  (0, 0) at its cursor, starts[0] = 0, which is tile (1, 0)'s first place: out[0] = P. So tile
  (1, 0) lists [P, P], not [Q, P]. No scene reaches it: `project`'s `columns` takes
  `first = max(…, x0)`, so a stored range starts at x0 or later (or is 1, for none). Repair,
  for a decision: `BoxedOne` also says `p.x0 ≤ range % 2¹⁶` (or `bin` starts at
  `max(range & 0xffff, x0)`, a source change). The first is a `requires` that `project_all`'s
  and `Frame::project`'s open goals would then have to show.
- B (`Frame::bin`'s `drawable`, `Frame::project`'s `ready`): each needs its stage function
  (`bin`, `project_all`) to ensure more, and those ensures sit on the open `stage` proofs.

**D: the float refinement goals.** The plan, and what is false.

*`develop` is false as stated.* `Light` holds of tiles that `develop` turns into bytes that the
spec does not allow. There are two ways. Neither is a scene: `draw_all` makes neither tile, so
`cex.py` has nothing to find. The fault is in the statement, which says too little about the
lanes.

1. *A non-finite lane.* `real` is `rat ∘ val`, and `val` is 0 for an infinity or a NaN. Take
   an empty scene, background (0, 0, 0), one pixel, T = 1, L = 0, rest = [] (`shown_start`).
   Let lane `left` be 1.0 and lane `red` be +∞. `Channel 0 (+∞)` holds, since real(+∞) = 0.
   `develop` computes fma(1, 0, +∞) = +∞, clamped to 1, giving 255.5 and the byte 255. The
   spec allows only 0 or 1.
2. *A large background against `left`'s absolute 2⁻⁴⁰.* `Unsigned` bounds the background only
   below. Take bg.red = 10¹⁰, T = 4·10⁻¹¹ (six opaque black splats), L = 0, and a `left` lane
   of T + 2⁻⁴⁰. `Light` allows that lane. The light is 0.4, so the spec allows the bytes
   101–103. `develop` computes 10¹⁰·(T + 9.1·10⁻¹³) = 0.409, and 255·0.409 + 0.5 gives 104.
3. *More than 16 columns.* `develop`'s `requires` allows `columns` up to `width − x0`, but it
   writes only the 16 columns of a tile's two vectors; pixels 16 and on keep whatever `out`
   held, which `Developed` must then allow. `draw_all`'s call passes
   `columns = min(width − x0, 16)`, so no run meets it.

Proposed repair, for a decision (none made here):
(a) `Light` says each lane is finite (`IsFinite x` in `Channel` and in `left`'s clause).
(b) Background channels get an upper bound B. `declines` would also hand a background above B
    to `plain`. That is a source change, but no test scene comes near it.
(c) `left`'s clause becomes absolute, near (1/16384) T.
(d) `develop` requires `columns ≤ 16`.

The proof below also needs, of each pixel, 0 ≤ T ≤ 1, L ≥ −1 per channel where L ≤ 2, and a
channel lane at most 2¹⁵ where L > 2. `draw_all` gives all three (T is a product of 1 − α
factors, the colours are at least −1/2 by `Stands`, and the sums are bounded as "the sums"
says). `specs/Tiles.antt` states the repair as `ChannelB`, `LightB` and `Bounded` (B = 4); no
contract uses them yet.

On (c): each draw rounds twice, `weight = α·left` and `left − weight`, a relative 2u, u = 2⁻²⁴.
After n draws with α ≥ 1/255 − ε, the absolute error is at most
2u·max_n n(1 − α)ⁿ ≤ 2u/(e·α) ≈ 1.5·10⁻⁵ < 1/16384, whatever n is.

With (a)–(c) and B = 4, `develop`'s budget: it needs its f32 of `weight·bg + red`, before
clamping, within 1/1000 + (1/2 − 2⁻¹⁷)/255 ≈ 2.96·10⁻³ of the light. The 1/1000 is the spec's ε
(v may be moved toward the float). The (1/2 − 2⁻¹⁷)/255 is what ⌊255c + 1/2⌋ leaves of the
spec's < 1, after the f32 rounding of 255c + 1/2. The error spent is:

- `Channel`: 1/1024 ≈ 9.8·10⁻⁴;
- B/16384: 2.4·10⁻⁴;
- the FMA's rounding: 2⁻²⁴·3.

That is about 1.2·10⁻³, so the margin is about 1.7·10⁻³. Where the light is above 2, `Channel`
gives a lane above 3/2, so both clamp to 1. `left` ≥ −1/16384 keeps bg·left above −B/16384.

*`draw_all`'s `left` and `Channel` may be false too (not shown).* "The sums" (above) bound a
pixel at n ≲ 2377 draws, because a vector stops 32 splats after all its lanes fall below
`STOP`. But one lane of a vector draws on for as long as another lane of it is bright, with no
bound on n. With worst-case one-sided rounding, after n ≈ 5000 draws at α ≈ 1/255, `left`'s
relative error bound n·2u ≈ 6·10⁻⁴ exceeds 1/4096 + 2⁻⁴⁰/T. A bright splat (c up to 16384)
drawn at such a depth can likewise put a channel more than 1/1024 off, even with L ≤ 2. Ordinary
rounding gives about √n·u and comes nowhere near either bound. No witness scene was built:
it needs every rounding in one direction. Two ways out:

- state the bounds per lane as above, absolute for `left`, and for a channel
  Σₖ k·2u·wₖ·cₖ ≤ 2u·C/α;
- or stop drawing a lane once its own `left < STOP`. `draw` already computes that mask for its
  stats. This is a source change that bounds n per lane.

*`draw_all`'s `pixels` is false as stated (proved).* `TileInput` lets `order` name a Gaussian
with no splat: the scene may lack it, or its `project` may be empty (a camera with fx = 0, a
Gaussian behind the camera). `Faint` holds of such a Gaussian vacuously, so `Thins` lets the
list leave it out. But the spec's `blend` at T = 1 has no light at all through such a Gaussian
(the strict rules halt only below 1/10000 + ε), so no `Ends`, and no `Light`, holds.
`empty_list_false` (`proofs/Bytes.antt` at 2736a407a; removed with the repair, which makes its
premise impossible) proved it for `draw_all`'s early return: a scene with
no Gaussians, order [0], an empty list, any tile. `TileInput` holds, and `Light` cannot, for
any `left`/`red`/`green`/`blue`. The call meets `draw_all`'s `requires` (1 ≤ rows ≤ 64,
1 ≤ columns ≤ 16), so `returns-then-len-eq0-clause-pixels` is false. The main `returns-clause-pixels`
falls the same way, with order [missing, g] and a list holding g's splat. `render` never makes
such a call: its order is an `Order` of a `Tame` scene, and `facts/specs/Exists.antt`'s
`projects` gives every Gaussian in it a splat (depth > 0.2 − ε > 0). Repair, for a decision:
`TileInput` (or `Faint`) also says that every Gaussian of `order` has a splat,
`(sp : Splat) × sp ∈ (gaussian scene i >>= project camera scene.sh_degree)`. That adds a premise
to `pixels`, and `render`'s proof supplies it from `projects`. `seen_order`
(`proofs/Bytes.antt`) proves that supply: an `Order` of a `Tame` scene, for any ε ≤ 2/10, is
`Seen` (`Seen` is the repair's premise, stated over the order's list).

*`draw_all`'s early return, under that repair (proved).* `start` gets a contract-only
`ensures { Fresh columns rows self.new.left … }` (`specs/Tiles.antt`): at each pixel in the
picture (rows below 64) `left` is 1.0, and every lane of every channel is 0.0. Its loop keeps
`OnesBelow`/`ZerosBelow` (`proofs/Invariants.antt`); the proofs are in `proofs/Start.antt`. The
mask `lanes + first < columns as f32` is true at a column c < columns because both sides are
whole f32s below 2²⁴: `whole32` (an integer cast is exact), `lane_number` (`lanes` holds
0.0…7.0), and `inside_lane` (the sum is exact by `add_val` and `fl-nat`, then `lt_iff`), in
`proofs/Bytes.antt`. From `Fresh`, `quiet_light` gives `Light` for an empty list, given `Seen`
(each Gaussian of the order has a splat): `skips` walks `shown_skip` along `Thins`, and
`quiet_ends` ends at T = 1 and L = black. So with the repair, `returns-then-len-eq0-clause-pixels`
is `quiet_light` applied to `start`'s `Fresh`.

*What each goal needs, in order:*

- `develop` (smallest; after the repair). Pieces:
  - a lane lemma: plain's `blend-develop-returns` (`plain/proofs/Develop.antt`), ported to
    binary32 (`plus`, `times`, `literal`, `check` and `as_byte` are format-generic), with the
    input bound 2.96·10⁻³ instead of 1/1024;
  - the lane meaning of `simd_max`/`simd_min`/`mul_add`/`to_array`;
  - plain's `clamp_swap`, `clamp_between`, `clamp_near` and `Is-max`/`Is-min`. They are in
    plain's crate, so they would be copied into `facts`;
  - `pixel_of` (`facts/specs/Blending.antt`) with `shown_end`/`shown_halt` for the three
    channels. `Ends` gives `rest ≡ []` (`shown_end`) or `halt` (`shown_halt`). The light is
    then L ⊕ bg·T;
  - loop invariants over `out`: rows below r and, in row r, columns below 8v are `Developed`;
    the rest of `out` keeps its length. With `line` a `&mut` sub-slice, this is a prophecy
    chain like `gather`'s.
- `draw_all`'s `pixels` ×2:
  - per lane, a `Shown` invariant through `draw`: `shown_skip` for a masked lane (`Thins` and
    `Stands`' "reach ≤ fq → faint"); `shown_draw` with a = the lane's f32 α;
  - α error: `Stands`' 10⁻⁶, the rows' 2.2·10⁻⁴, exp's 10⁻⁵ and the far route's 2·10⁻⁶,
    together below 2.5·10⁻⁴ < ε. It needs FACT rows and exp as lemmas, and neither exists;
  - colour: `Stands`;
  - `settle`'s forgetting gives `halt` (FACT stop);
  - plain's `channel_step`/`end_channel` (`plain/proofs/Pixel.antt`) are binary64 and per
    pixel, a guide but not reusable as they are.
  
  This is the largest piece: the vector masks (`hit`, `reached`) must be tied to `fq < reach`
  per lane.
- `project_all`'s `stage` (`Projected`: `Stands`, `Finite`/`Sized`, the keys, places and
  counts). It needs FACT centre (`facts/specs/Sums.antt` has the compensated sums), reach/ln,
  direction (plain's `Hues`/`Shading` lemmas are the binary64 counterparts) and q-region
  (`facts/specs/Footprint.antt`). It also has no loop invariants yet. This is the longest.
- `render`/`render_capped`: composition, as listed under "render's proof" (round five). It needs
  `Frame::project`'s `ready`, `Frame::bin`'s `drawable` and the two `stage`s of `bins`, plus
  the lemma `picture (strict a) ⊆ picture (strict b)` for a ≤ b (`declines`, `wild`,
  `crowded`). `render_capped` also needs the capped mode's standard order (absolute 2⁻¹⁰, Tame's
  depth bound).

*`develop`, done as far as the false statement allows.* Everything but the final step is
proved, and the final step is proved under the repair:

- `levels` gets a contract-only `ensures { Levels v result }`: per lane, the clamp by
  `simd_max`/`simd_min`, then ·255 and +1/2, each rounded to f32 (`raster-levels-returns`,
  `proofs/Bytes.antt`). `byte` gets `ensures { result ≡ float_as_unsigned 8 v }` (by `auto`).
- `develop`'s loops (`loop-r`, `loop-v`, `loop-lane`) keep `Written` / `Lined`
  (`proofs/Invariants.antt`): every pixel written so far, in a column below 16, is `Made` from
  its lanes. `Made` is the lane's FMA, `Levels` and `as u8`, channel by channel
  (`specs/Tiles.antt`). Proofs: `chan`, `lent_front`/`lent_part` (the `&mut` row as a
  `LendsBetween` of `out`) and the two `preserved` goals in `proofs/Develop.antt`.
- The lane lemma, binary32: `lane_byte`, `lane_clamp`, `lane_light` (light ≤ 2),
  `lane_saturated` (light ≥ 2), joined by `≤_cases` in `channel_develop`: the byte is in
  `develop (1/1000) (L + bg·T)` (`proofs/Bytes.antt`). It needs `crate`'s new dependency on
  `//examples/ray_tracer/lemmas` (`Estimate`, `Near`, `Pixels.as_byte`, `Reals.bit`).
- `developed_of` (`proofs/Bytes.antt`): `LightB`, `Bounded`, `Written`, `columns ≤ 16` and
  `x0 + columns ≤ width` give `Developed`, via `shown_end`/`shown_halt` and `pixel_of`, and the
  row and column of `out`'s index by `mul-add-div_right`.

So with the repair, `returns-clause-pixels` is `developed_of` applied to the loop's last
`Written`. Without it, the goal stays open: it is false (1–3 above).

Goals after this part (`dev.sh`, whole crate): **24**, against 28 at its start. Count them as the
`goal NAME, line …` lines. `grep -c '^ *goal '` gives one more (25, and 29 at the start, the
figure the sixth part reported), because it also matches a hypothesis named `goal` in
`bins::sort`'s goals, from its `let goal = total * (i + 1) / parts`.

| function | goals | change |
|---|---|---|
| `draw_all` | 2 | −2 (`cast-first-2` by `.max(0.0)`, `overflow_sub-r` by `Low`); left: 2 `pixels`, both false as stated (`empty_list_false`) |
| `bins::bin` | 5 | (4 counting in the closure; `stage`, false as stated: ranges not bounded below by x0) |
| `bins::sort` | 3 | −1 (`stage` when nothing is visible); left: `take`, `sum` (needs visible < 2³², which `requires` allow), `stage` (false as stated: slots not rising) |
| `scatter`, `scatter_runs` | 3, 3 | (key ≥ base; counting ×2: their `requires` say nothing yet of `base`, `next` or the output, which `sort`'s counting must supply) |
| sort's histogram closure | 2 | (key ≥ base; counting, which needs visible < 2³²) |
| `Frame::raster` | 0 | −1 (`overflow_add-stats`, by `wrapping_add`) |
| `Frame::project`, `Frame::bin` | 1, 1 | (`ready`, `drawable`) |
| `project_all`, `develop` | 1, 1 | (`stage`; `pixels`, false as stated: loops and lanes proved, and `developed_of` under the repair) |
| `render`, `render_capped` | 1, 1 | |

### Round five, eighth part: the repairs applied

All of these are inner contracts between fast's stages; `render`, `render_capped`, `check`,
`Tame` and the tolerances are as they were.

1. `develop` and `draw_all` speak `LightB`/`ChannelB`/`Bounded` (`specs/Tiles.antt`; the old
   `Light` and `Channel` are gone): finite lanes, `left` within an absolute 1/16384 of T,
   0 ≤ T ≤ 1, L ≥ −1 where L ≤ 2, a channel lane at most 2¹⁵ where L > 2, and a background
   from 0 to 4 (`Bounded`, a premise of `develop`'s `pixels`). `develop` also
   `requires narrow { columns ≤ 16 }`. Its `pixels` is proved: `developed_of` applied to the
   loop's last `Written` (`raster-impl-Tile-develop-returns-clause-pixels`, `proofs/Develop.antt`).
2. `TileInput` gains `Seen` (moved to `specs/Tiles.antt`): each Gaussian of the order has a
   splat. `render` will supply it by `seen_order`. `draw_all`'s early return is proved:
   `quiet_light` (now giving `LightB`) applied to `start`'s `Fresh`
   (`raster-impl-Tile-draw_all-returns-then-len-eq0-clause-pixels`, `proofs/Start.antt`).
3. `Sortable` and `bins::sort` (`requires slots`) say the visible keys' slots rise strictly
   (`RisingSlots`, `specs/Stages.antt`). `Frame::sort`'s call discharges it.
4. `BoxedOne` says `p.x0 ≤ range % 2¹⁶`, the lower end of each stored row of columns.
5. `Sortable` and `bins::sort` (`requires few`) say visible < 2³². Where `ready` gets it: from
   `Tame`'s first conjunct, `length scene.gaussians < 4294967296` (`model/specs/Tame.antt`),
   and `Projected`'s `count ≤ n` per chunk (the visible are at most the Gaussians). But
   `Frame::project` does not require `Tame`: `ready` needs one more inner `requires` on
   `Frame::project`, `length scene.gaussians.now < 2 ^ 32`, which `render` discharges from
   `Tame`. `Projected`'s slots alone (first + k, a u32 in the key) give only ≤ 2³². It is not
   added yet, as `ready` is far from closed (below).
6. Source change: `declines` also hands a background channel above 4 (or a NaN) to `plain`
   (B = 4 in `Bounded`). It is a fallback like the others: the public contract is unchanged,
   because `plain`'s is the stricter one. Checks: gate 52 of 52 within 1 at 1 and 2 threads,
   every line's statistics identical to the previous gate; `cex.py` 0 misses on both renderers,
   with two new scenes, `bright` (background 4.5, which `demo fast` hands to plain) and `edge`
   (background 3.99, drawn by fast); A/B at one thread, before → after: synth_big 318.49 →
   319.01 ms (+0.2%), bicycle 223.01 → 222.45 ms (−0.3%), noise.

*`draw_all`'s n per lane: the proof-only route, and the split.* A lane draws on for as long as
another lane of its vector is bright, so n per lane is unbounded; the bounds per lane hold for
every n. With u = 2⁻²⁴ and each drawn α at least 1/256:

- `left`: each draw rounds `weight = α·left` and `left − weight`. The second error is relative
  to the new `left`, the first is α of the old one, so a draw adds at most u·left_old of
  absolute error, which later draws only shrink. After n draws the error is at most
  u·left_n·Σₖ 1/(1 − αₖ) ≤ u·(max_n n(1 − 1/256)ⁿ⁻¹ + 1) ≈ 5.7·10⁻⁶, whatever n is.
  `LightB` keeps 1/16384 ≈ 6.1·10⁻⁵.
- a channel where L ≤ 2: colours are at least −1/2 (`Stands`), so Σₖ wₖ|cₖ| ≤ L + 1 + 1/2 ≤ 3.5
  and every partial sum is below 4. The k-th weight is off by about k·u relatively, and
  wₖ|cₖ| ≤ 16384(1 − 1/256)ᵏ⁻¹; the worst placement of the 3.5 gives at most 8.0·10⁻⁴. Each
  FMA `red = weight·c + red` rounds once, by at most half an ulp of a sum below 4 (2⁻²³) and at
  most the term itself: Σₖ min(2⁻²³, 16384(1 − 1/256)ᵏ⁻¹) ≤ 8.1·10⁻⁴. Together 1.6·10⁻³.
- where L > 2, the same sums are off by a relative 10⁻³ or so, so the lane stays above 3/2.

The split: `ChannelB` is now within 1/400 = 2.5·10⁻³ (was 1/1024), `left` stays within 1/16384.
`develop` then spends 1/400 + 4/16384 + 3·2⁻²⁴ ≈ 2.74·10⁻³ of its 2.96·10⁻³, and its proof
went through with only the constant changed (`lane_light`, `channel_develop`). The per-lane
stop (a source change) is not needed. These are worst-case estimates, computed, not proved:
the `Shown` invariant through `draw` that would carry them is the open part of `draw_all`.

*NEXT B–D: what 3–5 unblocked, and what they did not.*

- `overflow_sub-digit` (sort's histogram closure, `scatter`, `scatter_runs`): in the first
  pass the keys are `keys`' visible ones and `Spans` gives base ≤ top. In passes 2 and 3 the
  keys are what the previous pass wrote into `spare` (or `keys`), and `spare` starts as any
  u64s. base ≤ top there needs that the previous pass wrote every one of `to[..visible]`, which
  is the counting argument (the runs, from the histograms' prefix sums, tile `to[..visible]`
  exactly), the same as `stage`'s permutation. So 3–5 do not unblock it by themselves.
- `scatter`/`scatter_runs`' `next < length to` and `next + 1 < 2³²`: they need `requires` that
  `next[d]` plus the number of `from`'s keys of digit d is at most `length to` (and below
  2³²), and `sort` has to supply those from its histograms. That is the counting argument
  too: the closures ensure their histograms (a ghost tally of keys by digit), and `sort`'s
  prefix sums give the runs.
- `Frame::project`'s `ready` and `Frame::bin`'s `drawable` need more of `project_all` than
  `Projected` says: `Spans` needs the workers' low/high over the keys, `Counted` the
  workers' tile counts, and `BoxedOne` the places' boxes and stored rows. So beyond the
  `requires` in 5, they wait for a stronger `project_all` stage.

Goals after this part (`dev.sh`, whole crate): **22**, against 24 at its start.

| function | goals | change |
|---|---|---|
| `draw_all` | 1 | −1 (early return); left: `returns-clause-pixels` (the per-lane `Shown` invariant) |
| `develop` | 0 | −1 (`pixels`, `developed_of`) |
| `bins::bin` | 5 | (4 counting in the closure; `stage`) |
| `bins::sort` | 3 | (`take`, `sum`, `stage`) |
| `scatter`, `scatter_runs` | 3, 3 | (key ≥ base; counting ×2) |
| sort's histogram closure | 2 | (key ≥ base, which in later passes needs the permutation; counting) |
| `Frame::project`, `Frame::bin` | 1, 1 | (`ready`, `drawable`) |
| `project_all` | 1 | (`stage`) |
| `render`, `render_capped` | 1, 1 | |

### Round five, ninth part: the counting goals

NEXT B, the counting goals, is done but for `overflow_sub-digit`. The counts are ghost tallies
in `specs/Stages.antt`: `digit_of` (a key's digit, as the code computes it), `count_digit` (a
list's keys of digit e), `chunk_at` (chunk j's visible keys, `keys[j·2048 ..][.. counts[j]]`),
`count_chunks` (digit e's keys of n chunks from a) and `summed` (a histogram's sum). The
lemmas are in the new `proofs/Histogram.antt`; `proofs/Runs.antt` carries the multi-thread
runs.

- Histogram closure: `requires few` (visible < 2³², and in the first pass the shown keys are
  `visible`); `ensures tallied` (the histogram's sum is at most the keys read, and `at` and
  `at + count` are `part`'s bounds of the split) and `ensures counted` (entry e is
  `count_chunks` of its chunks in the first pass, `count_digit` of its run after).
  `overflow_add-histogram` is proved: an entry is at most the sum, at most `visible`.
- `sort`, one thread: the prefix sums (`loop-d`) give entry d = the sum below d, and the sum
  stays at most `visible` (`overflow_add-sum` proved). `scatter` gains `requires room` (entry d
  plus `from`'s keys of digit d fit in `to` and stay below 2³²) and `ensures counted` (entry d
  moves on by exactly those keys); its `in_bounds-to` and `overflow_add-next` are proved. Both
  call sites are proved: in the first pass a `loop-j` invariant has entry e = its prefix sum
  plus digit e's keys of the chunks below j, and with all chunks that is at most the sum
  through e (`chunks_mono`, `chunk_is`); in later passes the sum through d.
- `sort`, several threads: `take`'s `requires` is proved (`pend`: what the histograms still
  hold, at most what is left of `to[..visible]`, telescoped over the parts by `tele`).
  `scatter_runs` gains the same `room`/`counted` contract with run d in place of `to`, and
  `ensures kept` (the runs keep their lengths); its `in_bounds-runs-2` and `overflow_add-next`
  are proved. The scatter closure gains `requires filled`: for each digit e up to `mask`, the
  part's entry is 0 and run e is as long as the part's keys of digit e (below 2³²). Its rooms
  are proved (a `loop-j` invariant over the chunks, as for one thread), and `sort` proves
  `filled` (`each-2-requires`): `Counts` (`loop-ws`) holds the closure's `counted` for every
  worker, and `Filled` (`loop-d-2`, `loop-i-2`) says digits below d have their run, as long as
  the count, from an entry now 0.

Still open of B and C, with what they need:

- `overflow_sub-digit` (histogram closure, `scatter`, `scatter_runs`): base ≤ a key's top half.
  In the first pass `Spans` gives it. In later passes the keys are the previous pass's
  `to[..visible]`, and `spare` starts as any u64s, so it needs every slot of `to[..visible]`
  written: the runs (prefix sums to prefix sums through d) tile `[0, visible)` exactly. That
  takes `summed (take (mask + 1) h) ≡ visible` (equality; only ≤ is proved) and `scatter`'s
  `ensures` naming the slots it writes. It is the same covering as `stage`'s permutation, and
  each goal is one goal for both passes, so none closes before that. Groundwork for it is
  proved in `proofs/Histogram.antt`: `digits_total` (the counts of digits 0 to mask add up to
  the keys, as every digit is at most the mask) and `summed_upto` (a histogram whose entries are
  f's sums to f's), which together give the equality in later passes.
- `sort`'s `stage` (the permutation and the order) and `bins::bin`'s four closure goals and
  `stage`: the bin closure's `slot < length out` needs the per-tile counts, which are
  `project_all`'s (`Counted`, FACT counts) and are not in `Binnable` yet. D (`ready`,
  `drawable`) waits for a stronger `project_all` stage, as in the eighth part.

NEXT E, as far as it went:

- FACT exp is now `exp16`'s `ensures close { ExpClose y result }` (`specs/Tiles.antt`): each
  lane of e^(8y), for y from −0.5725 to 0, within a relative 10⁻⁵. Its status is an open goal
  (`raster-exp16` `returns-clause-close`), not an axiom. The bound was checked by running every
  f32 y in [−0.5725, 0] through the code (numpy, the products in f32, the FMAs as an f64
  product-and-sum rounded to f32): at most 8.84·10⁻⁶ relative, at y = −0.57235.
- FACT rows is not stated: the rows are worked out inline in `draw_all`, with no function to
  carry the contract, and making one is a source change.
- `draw_all`'s `pixels` has the split above but no `Shown` invariant yet.

Item 5 stands as written in the eighth part: `ready` gets visible < 2³² from `Tame`'s first
conjunct through one more `requires` on `Frame::project`, not added while `ready` is far from
closed. The `.max(0.0)` sentence of the seventh part already says that a negative bottom also
becomes 0, and that no proof step relies on a skipped splat; none written since does.

Goals after this part (`dev.sh`, whole crate): **16**, against 22 at its start.

| function | goals | change |
|---|---|---|
| sort's histogram closure | 1 | −1 (`overflow_add-histogram`); left: `overflow_sub-digit` |
| `bins::sort` | 1 | −2 (`sum`, `take`); left: `stage` |
| `scatter` | 1 | −2 (`in_bounds-to`, `overflow_add-next`); left: `overflow_sub-digit` |
| `scatter_runs` | 1 | −2 (`in_bounds-runs-2`, `overflow_add-next`); left: `overflow_sub-digit` |
| sort's scatter closure | 0 | (its new `room` goals proved) |
| `bins::bin` | 5 | (4 counting in the closure; `stage`) |
| `Frame::project`, `Frame::bin` | 1, 1 | (`ready`, `drawable`) |
| `project_all` | 1 | (`stage`) |
| `draw_all` | 1 | (`pixels`) |
| `exp16` | 1 | +1 (FACT exp, stated, open) |
| `render`, `render_capped` | 1, 1 | |

### Round five, tenth part: `bins::bin`'s counting, and two statements found false

**The bin closure's slots, proved.** The closure's four counting goals (`in_bounds-out`,
`overflow_add-deref_mut`, the same two in the wide-box branch) and the loop goals they needed
are proved (`proofs/Bands.antt`). The closure gains `requires counted`: in its band, tile t's
next start is t's start plus `length (listed …)` of t, and every start of the band's tiles is at
most `first + length out`. Its invariants (`proofs/Invariants.antt`):

- `loop-t`: each tile done so far has count = start − `first`.
- `loop-k`: `Slots0`: each tile's count + `first` = its start + its ids among the first k places.
- `loop-ty`, `loop-tx` (and `-2`): `Band`: the same, plus place k − 1's id (`cond (meets …) 1
  0`) on the tiles `done` (rows before `ty`, and in row `ty` the columns before `tx`).

So a tile's next slot is start + (ids so far) − `first` < start + (all its ids) − `first` = next
start − `first` ≤ `length out` (`slot_fits`, with `listed_take_le`), and below 2³² because the
next start is a u32. One step of a row is `band_step` (`at_set` and `tile_index`). The
`meets_*` lemmas give `meets` in each case: outside the rows or columns, a thin box, a wide
box's range.

`bins::bin` proves `counted` (`each-requires`) from a new `Steps` invariant: each start is the one
before plus `tally` of the workers' counts of its tile (`loop-t`, `loop-i`, then carried through
`loop-i-2`, `loop-row` and `loop-ws`; lemmas `steps_set`, `tally_take_suc`, `tally_take_all`),
with `Counted`'s tally = `length (listed …)`. `loop-ws`'s band facts gain `first + length out`
= the start of the band's last row.

The closure now also ensures what it wrote, proved:

- `ensures wrote`: each tile's ids, `listed`, are in `band.new.out.old` from its start less
  `first`, in order.
- `ensures kept`: the band's `out.new`, its `first` and the run's length are unchanged.

For these it gains `requires rising` (the starts rise up to the band's last tile), proved at
`each` from `loop-ws`'s `Rising`. The invariants gain `Seg0` (`loop-k`: tile t's ids among the
first k places are at `out[start − first ..]`) and `SegB` (the row loops: the same, plus place
k − 1's id next on the tiles done that it meets). Lemmas:

- `seg_next`: one more place;
- `seg_step`: one write, which touches no other tile's ids. Runs of two tiles do not meet,
  because the starts rise (`apart`).
- `cond_one`, `tile_lt`, `tile_before`, `take_all`.

**`bins::bin`'s `stage` was blocked, by the language; no longer.** `Bins` reads `list.new`. Per band, that
is `out.new`, the prophecy of the `&mut [u32]` that `take` lent. The closure ensures
`out.new ≡` the old prophecy and says what `out.old` ends as. Nothing then says `out.new ≡ out.old`:
`drop(bands)` gives, for each `Binning`, only `x.worker.new ≡ x.worker.old`. `#[derive(Drop)]` on
`Binning` resolves its `&mut Worker` field but not its `&mut [u32]` field, although `MutSlice`'s
own `Drop` has `dropped = it.new ≡ it.old`. I found this by asking for the type of
`known.drop.ensures.value` in `bins-bin-returns-clause-stage`:

```
(index : ℕ) → (x : bins-Binning-Value) → HasAt known.borrow-deref_mut-4.new index x
  → Lift {0, 𝓁} (x.worker.new ≡ x.worker.old)
```

There were two ways out, a compiler change or taking each `Binning` apart in `bin`. A third,
already used for `Projecting`, turned out to work and is now in: `Binning<'a, O>` takes its run's
type as a parameter (always `&mut [u32]`), and a derived drop shows the drop of a field whose type
is a parameter. `drop(bands)` now gives, for each band, `x.worker.new ≡ x.worker.old` and
`x.out.new ≡ x.out.old`. `Scatter<'a, R>` in `sort` got the same (its runs, `Vec<&mut [u64]>`):
`drop(runs)` now gives each run's `new ≡ old` as well, which `sort`'s `stage` and the later passes'
`overflow_sub-digit` will need. In the proofs the values are `Band-Value` and `Scatter-Value`
(`proofs/Invariants.antt`), the two types at `MutValue (List ℕ)`.

This is a change of type only, but the binary differs (from byte 25, the entry point, same size, as
with `Projecting`), so it was checked as a code change: the gate 52 of 52 at 1 and 2 threads;
the 52 pictures the same bytes as the build before (`demo.s46pre`, 1 and 2 threads); `cex.py`
0 misses for fast and plain; A/B at 1 thread, 4 rounds, before / after, ms: synth_big bin
15.20 / 15.25, total 311.2 / 315.4 (project and raster, untouched, account for it); bicycle bin
10.68 / 10.27, total 219.7 / 217.4. Noise. (`fast-proof-scratch/abt4.txt`, `abt5.txt`,
`gate27.log`, `gate28.log`.)

Part of the plumbing is already proved. `loop-ws` now carries five more facts, from `take`'s
`writes_back`, `push`, the lengths of the lent runs and the rows the workers were given:

- `rest-initial.new ≡ outs bands ++ rest.new`, where `outs` is the bands' `out.new`s, one after
  another;
- band p's run starts at `length (outs (take p bands)) = first`;
- the next band starts at `length (outs bands)`;
- the last worker left ends at `rows_count` (from `loop-i-2`'s new clause: once `i = parts`,
  `row = rows_count`);
- every row below the next worker's `at` is in some band (`at ≤ ty < count`), so at the loop's
  end every row below `rows_count` is.

The tactic no longer finds `loop-ws-init` on its own, so it is answered in `proofs/Bands.antt`:
`grind_qf` for the old clauses, and by hand for the rest's length (`grown`: `resize` to a longer
length leaves the list that long) and the two new clauses.

**`bins::bin`'s `stage` is proved** (`proofs/Bands.antt`, `bins-bin-returns-clause-stage`). The
end of `starts` is `Ends`. For a tile (tx, ty), `loop-ws`'s coverage gives the band p with
`at ≤ ty < count`; `each`'s `done` gives its `wrote` and `kept`, and the drop `out.new ≡ out.old`,
so the band's lent run (`out.new`, which is what `outs` reads) holds the tile's ids from its start
less `first`. `index-rest`'s `LendsTo` and `loop-ws` give `list.new ≡ outs bands ++ …`, and
`tile_run` reads the tile's run there; its length, b − a, is `Steps` with `Counted`.

**`BoxedOne` was false; restated.** It said each wide-box row's range starts at or after `x0`
and ends at or before `x1`. `columns` returns 1 (first 1, last 0) for a row where the region
misses the box's columns, and then `range % 2¹⁶ = 1 < x0` whenever `x0 ≥ 2`. A tilted region
past the picture's right edge can do that: in its rows wholly right of the picture, `first`
is past `x1`. The clause now says it only of a range that is not empty:
`range % 2¹⁶ ≤ range / 2¹⁶ → (x0 ≤ range % 2¹⁶) × (range / 2¹⁶ ≤ x1)`. The bin closure only
reads a range's columns when it is not empty, so nothing that used it changed but `meets_wide`'s
hypothesis.

**`ready` was false when the frame is wild; restated.** `project_all` writes
`at = worker << 28 | (ranges.len() & 0x0fff_ffff)` and flags `crowded` (so the worker `wild`)
once `ranges` reaches 2²⁸. Past that a place's `at` names the wrong row, so `BoxedOne` and
`Counted` fail, and `Sortable` with them. A tame scene can get there: thousands of Gaussians,
each covering a 32768-by-32768 picture, have up to 512 rows of tiles each. `render` never sorts
such a frame: it checks `Frame::wild` first. So:

- `ready` is now `Mild self.new.workers → Sortable …`, with `Mild` = no worker wild
  (`specs/Stages.antt`).
- `Frame::wild` gains `ensures calm { result ≡ false → Mild self.now.workers }`, proved.
- `render`'s call of `sort` still proves its `requires` from the two by itself.

This is a contract-only change to `lib.rt`.

**`Frame::bin`'s `drawable` is false as stated (witness).** Take a frame with `camera = Some c`,
`c.width = 0`, no places, `visible = 0`, one worker with zero counts, and `columns = rows = 0`.
`Binnable` holds and `bin` returns `Some(0)`, so `crowded` is false. But `Drawable` needs
`1 ≤ c.width`. Separately, `list` only grows, so entries past `total` from an earlier frame may
name an id ≥ `length found` or a splat that is not finite. Two ways out, both yours to choose:

1. `Frame::bin` requires the frame's camera, `found` and `list` facts as a frame invariant, which
   `Frame::project` would ensure and `Frame::sort` keep.
2. `bin` truncates `list` to `total`. This is a source change.

Not changed.

**`overflow_sub-digit`.** Stands as in the ninth part. The other way is a source change, your
call: compute the digit with `wrapping_sub`, so a key below `base` gives some digit instead of
an overflow, and the obligation moves into `stage`'s covering argument.

**Needed from the projection proof.** These are the clauses `ready` needs of
`project_all`/`project::view`/`columns`, beyond `stage` (`Projected`), each on that function's
own variables. `ready` is proved from them taken as hypotheses on `project_all`'s result.
`project` (the one-splat function) is not called on fast's path, so nothing is needed of it.

- `columns` (`project.rt`), new `ensures range`:
  `result % 2 ^ 16 ≤ result / 2 ^ 16 → (x0 ≤ result % 2 ^ 16) × (result / 2 ^ 16 ≤ x1)`.
  The empty case returns 1, which this allows.
- `project_all`, new `requires`:
  - `worker < 16`, which `Frame::project`'s closure has as `i < 16`;
  - `length counts.old ≡ view.columns * view.rows`, or `≤`.
- `project_all`, new `ensures`, with `R` the frame's final ranges and `rs` this worker's list
  in it (`get_elem? R worker ≡ some rs`, and `take (length ranges.new) rs ≡ ranges.new`):
  - `grows`: `take (length ranges.old) ranges.new ≡ ranges.old`. Earlier chunks' rows stay.
  - `bounds`: `(k key : ℕ) → k < result.0 → get_elem? keys.new k ≡ some key →
    (result.1 ≤ top key) × (top key ≤ result.2)`. This gives `Spans`, with `found = high ≥ low`.
  - `boxed`: `result.3 ≡ false → (R : List (List ℕ)) (rs : List ℕ) → get_elem? R worker ≡ some rs
    → take (length ranges.new) rs ≡ ranges.new → (k : ℕ) → k < result.0 → (p : project-Place)
    → get_elem? places.new k ≡ some p → BoxedOne R view.columns view.rows p`.
  - `counted`: `result.3 ≡ false →` (the same `R`, `rs` premises) `→ (length counts.new ≡ length
    counts.old) × ((tx ty c0 c1 : ℕ) → tx < view.columns → ty < view.rows
    → get_elem? counts.old (ty * view.columns + tx) ≡ some c0
    → get_elem? counts.new (ty * view.columns + tx) ≡ some c1
    → c1 ≡ c0 + length (listed R (take result.0 places.new) tx ty))`.
- `project::view`, new `ensures`: `result.columns ≡ (camera.width + 16 - 1) / 16` and
  `result.rows ≡ (camera.height + 64 - 1) / 64`. `Frame::project` sets its own `columns` and
  `rows` the same way, and `boxed`/`counted` are over `view`'s.

`RisingSlots` and the slots inside `found` follow from `Projected` as it is. `visible < 2³²` is
item 5: one more `requires` on `Frame::project`, from `Tame`.

Goals after this part (`dev.sh`, whole crate): **11**, against 16 at its start.

| function | goals | change |
|---|---|---|
| sort's histogram closure | 1 | (`overflow_sub-digit`) |
| `bins::sort` | 1 | (`stage`) |
| `scatter`, `scatter_runs` | 1, 1 | (`overflow_sub-digit`) |
| bin closure | 0 | −4 (`in_bounds-out`, `overflow_add-deref_mut`, both branches; new `wrote`, `kept` proved) |
| `bins::bin` | 0 | −1 (`stage`, after `Binning<'a, O>`, whose drop ends the runs; `each-requires` with `counted`, `rising`) |
| `Frame::wild` | 0 | (new `calm`, proved) |
| `Frame::project`, `Frame::bin` | 1, 1 | (`ready`, now under `Mild`; `drawable`, false as stated) |
| `project_all` | 1 | (`stage`, the other agent's) |
| `draw_all` | 1 | (`pixels`) |
| `exp16` | 1 | (FACT exp, open) |
| `render`, `render_capped` | 1, 1 | |

**Toward the sort's covering.** `sort`'s histogram closure now ensures, in later passes,
`summed (take (mask + 1) histogram) ≡ count` (it said `≤`): `summed_upto` and `digits_total`
give it (`proofs/Histogram.antt`, `bins-sort-closure-1-Fn-call-returns`, the other clauses by
`grind_qf`). This is the equality the covering of `to[..visible]` needs, with `Scatter<'a, R>`'s
drop above; the covering itself, and so `overflow_sub-digit` in later passes and `sort`'s
`stage`, are not done.

### Round five, tenth part, continued: `Modest`, `--untamed` and the regression scenes

`Tame` gained `Modest` (`model/specs/Tame.antt`), and the demo refuses a scene that fails
`plain::check`. The demo now takes `--untamed` (anywhere among its arguments): such a scene is
then rendered anyway, with a line on standard error that it is outside every contract. Without the
flag the refusal stays.

`bench/tools/cex.py` marks the scenes that fail `check` (`UNTAME`: needle, loud, dim, far, all by
`Modest`). It runs each untame scene as is, where the demo must refuse it (a miss otherwise), and
with `--untamed`, where its pixels are still checked, as robustness tests. Tame now: tile, eye,
bright, edge and the new farmodest. farmodest is far's mechanism as far as `Modest` lets it go: a
side-on needle with scale·fx just under 2¹⁵ whose centre is 1.3·10⁵ pixels off (fast's far
route), crossing the picture with α up to 0.46. A `Modest` splat reaches at most about 5.5·10⁵
pixels from its centre, so far's 4·10⁷ cannot recur. Its bytes are the exact oracle's
(`proof-scratch/study/oracle.py`), and 40 such needles from the same generator drew with no miss.
needle, loud and dim have no tame variant: an uncompensated m.x is off by up to 2⁻⁵²·|pos|, and
with |pos| ≤ 4096 and scale·fx ≤ 2¹⁵ that moves α by about 10⁻⁷, inside even plain's ε (a trial
outside `Tame`, pos 2²⁰ at fx = 8, gave 3·10⁻⁵). `cex.py` 0 misses for fast and plain; the gate,
with the demo that checks `Modest`, 52 of 52 at 1 and 2 threads, so every gate scene is `Modest`.

## The spec, from a fast renderer's side

Nothing in the spec stood in the way of speed. Every optimisation kept here is inside it with
room to spare, and the measured differences from the oracles are 1 level. The tolerance did cost
care in three places: the f32 rows (the `far < 256` guard), the f32 colour (fallback above
16384), and the f32 sums (fallback for a background below 0 or above 4).

The spec as `fast` was first written against (now `standard`) was loose in three places, each
letting a conforming renderer differ visibly from the reference: q ≥ 9 could be skipped (the
capped mode differs from refsplat by up to 55 levels, on 3.5% of the pixels of
saint-germain-villas); depths within an absolute ε could swap (synth_big has splats at depth
9.2136 ± 10⁻⁵ that are not alike, and keys cut to 2⁻¹⁰ moved pixels by 160 levels); and the stop
was optional and could come late. The strict rules close the first two and bound the third by
the light still to come. The default mode needed no change for them: it never skipped by q,
kept the full f32 key, and its lazy stop already tested the light carried, not T(1 − α).

## Correctness gate

Round four (threads without raw pointers): every picture the same bytes as before at 1, 2, 3 and 4
threads, and `gate.sh` with THREADS="1 2" pinned to CPUs 0–1 passed 52 of 52 (exit 0).

Round five (`demo fast` through `render`'s exits, flat lane arrays, rounding casts): `gate.sh`
with THREADS="1 2" pinned to CPUs 0–1 passed 52 of 52 (exit 0); every picture of cameras 0–3 is
the same bytes as cde8f9e19's; `cex.py check … fast`: 0 misses on the five scenes.

`bench/tools/gate.sh [--cap] [scene ...]` renders every camera of every scene, at 1, 3 and 4
threads, in the default mode (or with `--cap` the capped mode). It passes a picture when no
pixel is off by more than 1 level from its oracle and the bytes are the same at every thread
count, and exits 1 otherwise. It also compares each picture with ref-double. The script's header
lists its environment (`WORK`, `DEMO`, `ORACLE`, `REFS`, ...), and `bench/RESULTS.md` says how
to build the oracle. The two references are:

- **oracle:** a copy of refsplat in double, with no early stop, sorted by the f32 of the depth as
  `fast` is. For the default mode it draws α ≥ 1/255 everywhere, with no 3σ rectangle
  (`--double --ideal --f32key`); for the capped mode it also skips q ≥ 9
  (`--double --cut9 --nostop`). Its source is not in the repository, for the reference's
  licence.
- **ref-double:** `refsplat --double`.

Default mode: against its oracle every picture of every scene is within 1 level, at 1, 3 and 4
threads, and the pictures are the same bytes at any thread count. Against ref-double the worst
pixels are 4–8 levels on the photographed scenes, 45 on one camera of saint-germain-villas and
28 on synth_big. All of that is the oracle against the reference: the uncapped oracle differs
from ref-double by the same amounts (28 on synth_big camera 1, 45 on saint-germain camera 2).
The reference stops each pixel early and cuts each splat at its 3σ tile rectangle, which drops
pixels with α ≥ 1/255 that the spec lets a renderer either draw or not.

Capped mode: against its oracle every picture is within 1 level, except one pixel of synth_small
camera 0 that is off by 3. There a splat has q = 9.00000 at that pixel, a threshold event that
the standard rules allow. Against ref-double the differences are 7 to 55 levels, from the q ≥ 9 skip
(the capped oracle alone differs from ref-double by 10–55) and the reference's early stop
(1–4).

The last run, on the build at the end of round three's log (after the spec's merge): `gate.sh`
with THREADS="1 2" pinned to CPUs 0 and 1 passed 52 of 52 pictures, and once more unpinned at
1, 3 and 4 threads (with the other agent's work running) 78 of 78, all the same bytes at every
thread count. Against the oracle at most 1 level everywhere, on 129–5983 pixels a picture;
against ref-double the worst pixels per scene were 2–5 (synth_small), 5–8 (bicycle), 4–5
(hornedlizard), 8–45 (saint-germain-villas), 4–8 (knock) and 17–28 (synth_big), as before the
round. Only round three's view direction changed any bytes (13 pictures, 1 to 5 channel values
each, by 1 level); its other changes leave every picture as it was. Against refsplat (f32) the
README's figures for `fast` (worst level and pixels off by more than 1, cameras 0 and 1) are
unchanged. `gate.sh --cap` (1 and 2 threads) passed 50 of 52 and so **exits 1**: the 2 failures
are synth_small camera 0, each with the one pixel above (off by 3, 1 pixel over the tolerance).
The builds of the two earlier rounds fail the capped gate on the same picture with the same
numbers, so the failure is not new, but it is a failure of the gate as written, and it stays
one: the gate has no allowance for it.

## Results

Round four's threads changed the times; its numbers are in Proof, above. What follows is round
three's.

Taken with `bench/tools/times.sh` at the end of round three's log. 1920×1080 (synth_small
640×360). Each system is run twice in turn (A, B, A, B), 7 frames a run; the table has the mean
over cameras 0 and 1 of the lower run median, in ms. `fast` is the default mode, `fast-cap` is
`SPLAT_CAP=1`, and "previous fast" is the build that round two ended with (commit fc8023a0a), in
its default mode, timed in the same runs. 1 thread is pinned to CPU 0 and 2 threads to CPUs 0
and 1 (`CPUS=0,1 THREADS="1 2"`), load below 2.2; the 1- and 2-thread `fast` was the build
before the spec's merge, whose drawing code and pictures are those of the final build. Round
two's own tables, taken under heavier load, had the same previous build at 224 ms on bicycle at
1 thread where these runs have 207. 4 threads are not pinned and share the machine with another
agent's work on CPUs 2 and 3 (load up to 3.0), so they are **noisy**: on synth_big, fastsplat
came out slower than fastsplat-avx2 and the previous build 32% slower than `fast`, which no
pinned run shows. Don't read anything into the 4-thread column but its rough size.

**1 thread** (pinned), ms:

| scene | fast | fast-cap | previous fast | fastsplat | fastsplat-avx2 | fastsplat / fast | previous / fast |
|---|---|---|---|---|---|---|---|
| synth_small | 4.5 | 4.3 | 4.8 | 7.1 | 9.3 | 1.55x | 1.05x |
| bicycle | 199.6 | 197.5 | 207.2 | 356.8 | 427.6 | 1.79x | 1.04x |
| hornedlizard | 138.4 | 131.5 | 143.2 | 216.3 | 271.0 | 1.56x | 1.03x |
| saint-germain-villas | 118.7 | 111.0 | 122.0 | 190.1 | 256.5 | 1.60x | 1.03x |
| knock-community-hall | 334.6 | 334.0 | 349.0 | 574.2 | 743.6 | 1.72x | 1.04x |
| synth_big | 307.9 | 301.8 | 321.7 | 475.3 | 520.0 | 1.54x | 1.04x |

**2 threads** (pinned), ms:

| scene | fast | fast-cap | previous fast | fastsplat | fastsplat-avx2 | fastsplat / fast | previous / fast |
|---|---|---|---|---|---|---|---|
| synth_small | 2.8 | 2.7 | 2.9 | 4.4 | 5.5 | 1.58x | 1.04x |
| bicycle | 111.3 | 111.5 | 114.8 | 183.4 | 219.4 | 1.65x | 1.03x |
| hornedlizard | 74.1 | 71.1 | 77.0 | 114.9 | 141.8 | 1.55x | 1.04x |
| saint-germain-villas | 62.8 | 59.4 | 64.9 | 102.5 | 135.9 | 1.63x | 1.03x |
| knock-community-hall | 182.0 | 181.4 | 186.4 | 303.9 | 386.3 | 1.67x | 1.02x |
| synth_big | 151.4 | 150.1 | 156.8 | 237.3 | 262.2 | 1.57x | 1.04x |

**4 threads** (not pinned, noisy), ms:

| scene | fast | fast-cap | previous fast | fastsplat | fastsplat-avx2 | fastsplat / fast | previous / fast |
|---|---|---|---|---|---|---|---|
| synth_small | 1.6 | 1.5 | 1.5 | 2.2 | 2.8 | 1.43x | 0.99x |
| bicycle | 56.5 | 56.0 | 58.4 | 92.5 | 108.5 | 1.64x | 1.03x |
| hornedlizard | 47.3 | 45.4 | 48.3 | 60.8 | 74.7 | 1.29x | 1.02x |
| saint-germain-villas | 33.0 | 31.4 | 34.0 | 53.3 | 69.5 | 1.62x | 1.03x |
| knock-community-hall | 95.3 | 94.2 | 96.1 | 154.0 | 198.0 | 1.62x | 1.01x |
| synth_big | 82.7 | 81.3 | 108.9 | 191.8 | 138.2 | (noise) | (noise) |

`fast` is 1.5–1.8× fastsplat at one thread and 1.55–1.67× at two, still short of the 2× aimed at;
round three took 3–5% off round two's build. The capped mode is at most 7% faster than the
default mode (saint-germain), and on bicycle and knock about as fast.

### The first round

As measured then, with refsplat. Mean over cameras 0 and 1 of the median of 7 frames, keeping
the lower of two invocations; 1-thread runs pinned to one CPU; load ≤ 1.8. A later rerun of
synth_small and bicycle with that round's last change (tiles claimed one at a time) gave, at 4
threads, 2.05 against fastsplat's 2.59 ms on synth_small (1.27×) and 72.4 against 99.5 ms on
bicycle (1.37×).

**1 thread**, ms:

| scene | fast | fast-cap | fastsplat | fastsplat-avx2 | refsplat | fastsplat / fast | fastsplat / fast-cap |
|---|---|---|---|---|---|---|---|
| synth_small | 5.2 | 4.9 | 6.8 | 9.2 | 177.4 | 1.31x | 1.39x |
| bicycle | 251.4 | 248.8 | 353.5 | 425.6 | 12255.8 | 1.41x | 1.42x |
| hornedlizard | 178.9 | 168.0 | 242.8 | 297.9 | 4082.2 | 1.36x | 1.45x |
| saint-germain-villas | 140.2 | 133.7 | 200.7 | 266.4 | 6166.9 | 1.43x | 1.50x |
| knock-community-hall | 407.0 | 397.0 | 616.5 | 768.3 | 30655.2 | 1.51x | 1.55x |
| synth_big | 355.0 | 348.3 | 488.3 | 536.9 | 7832.2 | 1.38x | 1.40x |

**4 threads**, ms:

| scene | fast | fast-cap | fastsplat | fastsplat-avx2 | fastsplat / fast | fastsplat / fast-cap |
|---|---|---|---|---|---|---|
| synth_small | 2.2 | 2.1 | 2.5 | 3.0 | 1.13x | 1.20x |
| bicycle | 76.5 | 76.7 | 101.2 | 118.2 | 1.32x | 1.32x |
| hornedlizard | 50.0 | 47.3 | 68.5 | 80.4 | 1.37x | 1.45x |
| saint-germain-villas | 41.5 | 39.4 | 59.2 | 75.9 | 1.43x | 1.50x |
| knock-community-hall | 115.0 | 113.0 | 165.3 | 203.8 | 1.44x | 1.46x |
| synth_big | 96.4 | 92.2 | 126.6 | 137.9 | 1.31x | 1.37x |

### Work counts (first round)

N_active counts the visible splats and N_pair the (splat, tile) pairs. N_eval counts pixel
tests: lanes of every vector drawn for `fast`, and lanes of every vector whose α is computed for
fastsplat. N_blend counts lanes inside the region with T ≥ 10⁻⁴ for `fast`, and lanes actually
blended for fastsplat. Mean over cameras 0 and 1. fastsplat's counts come from an instrumented
copy of fastsplat, which is not in the repository.

| scene | system | N_active | N_pair | N_eval (pixel tests) | N_blend | blend/eval |
|---|---|---|---|---|---|---|
| synth_small | fast | 17k | 41k | 3.40M | 2.14M | 63% |
| synth_small | fast-cap | 17k | 39k | 3.03M | 1.86M | 61% |
| synth_small | fastsplat | 17k | 62k | 8.53M | 2.13M | 25% |
| bicycle | fast | 909k | 2.13M | 120.97M | 41.76M | 35% |
| bicycle | fast-cap | 909k | 2.10M | 117.98M | 40.40M | 34% |
| bicycle | fastsplat | 910k | 3.84M | 516.39M | 41.43M | 8% |
| hornedlizard | fast | 660k | 1.17M | 108.72M | 75.48M | 69% |
| hornedlizard | fast-cap | 660k | 1.12M | 94.61M | 64.30M | 68% |
| hornedlizard | fastsplat | 660k | 1.76M | 236.70M | 74.25M | 31% |
| saint-germain-villas | fast | 328k | 1.20M | 113.54M | 73.50M | 65% |
| saint-germain-villas | fast-cap | 328k | 1.13M | 101.34M | 64.42M | 64% |
| saint-germain-villas | fastsplat | 329k | 2.29M | 310.23M | 72.28M | 23% |
| knock-community-hall | fast | 1.45M | 3.32M | 246.29M | 150.17M | 61% |
| knock-community-hall | fast-cap | 1.45M | 3.31M | 243.85M | 148.39M | 61% |
| knock-community-hall | fastsplat | 1.47M | 6.08M | 849.05M | 149.88M | 18% |
| synth_big | fast | 1.71M | 2.46M | 71.84M | 26.64M | 37% |
| synth_big | fast-cap | 1.71M | 2.39M | 65.12M | 23.08M | 35% |
| synth_big | fastsplat | 1.71M | 3.31M | 294.21M | 26.38M | 9% |

`fast` tests 2.2–4.3× fewer pixels than fastsplat for the same blends. Its tiles were 16 × 32
against fastsplat's 16 × 16, yet it has 26–48% fewer pairs, because the tiles listed for a splat
are the exact ones its region meets.

## Experiment log

Unless noted, the times are 1 thread, camera 0, best of 5, in ms. Another agent was running at
load 2–3 throughout. Times for each stage are in the order project / sort / bin / raster.

The changes below are kept unless marked otherwise:

| change | effect | kept |
|---|---|---|
| v1, one thread | bicycle: 71 / 14 / 203 / 250 = 539 | |
| Bin reads places gathered in depth order. The rasterizer reads splats in scene order. | bin 203 → 57, total 382 | yes |
| f32x8 group masks, chunked gather of 32 splats | raster 233 → 193 | yes |
| threads: dynamic raster, parallel project, sort and bin | bicycle at 4 threads: 195 (under load) | yes |
| bin: boxes one tile wide or high skip `columns` | synth_big count 76 → 28; bicycle 47 → 33 | yes |
| boxes of pixel centres (ceil/floor), dropping splats that cover none | pairs: bicycle 2.745M → 2.653M, synth_big 2.93M → 2.74M; synth_big total 496 → 422 | yes |
| rows' numbers from the f32 group setup instead of f64 per row | raster 197 → 191 | yes (needed for the next row) |
| no counters in the hot loop; next = left·(1−α) | no change | yes |
| groups of 8 rows from the splat's top row, not aligned to the tile | raster: bicycle 193 → 158, saint-germain 123 → 102 | yes |
| lazy stop (above) | raster: bicycle 158 → 139, saint-germain 102 → 86 | yes |
| 16-byte Place; columns of tiles computed in project | bicycle: project 80 → 91, sort 27 → 18 (gather 12 → 4), bin 51 → 31; total 330 → 282 | yes |
| sort keys cut to two radix passes (2⁻¹⁰ steps, as the spec allows) | sort bicycle 14 → 10, but against ref-double max 160 on synth_big. That scene has coincident splats at depth 9.2136 ± 10⁻⁵, which swap. | **no** |
| the same, dropping only the bits needed for two passes | against ref-double max 39 | **no** |
| 13-bit digits (fewer passes) | sort: bicycle 16.6 → 19.5, synth_big 36 → 45 | **no** |
| persistent pool, condvar | synth_small at 4 threads: 3.8 → 3.1 | yes |
| pool spins before sleeping | synth_small at 4 threads: 3.04 → 2.50 | yes |
| dynamic chunks in project | robust under load | yes |
| one rotation matrix; quick ln, only for o < 0.353 | project −3% | yes |
| f64x4 projection, scalar SH tail | project: bicycle 89 → 77, synth_big 155 → 133 | yes |
| SH with f64 FMA | project: bicycle 78 → 74, synth_big 135 → 126 | yes |
| sort on 1 thread below 100k splats | synth_small at 4 threads: 2.28 → 2.24 | yes |
| output not zero-filled | raster −1 ms at 4 threads | yes |
| fast-path guard 1024 → 256 px (budget) | no change | yes |
| tile counts made in `project`; bin fills by bands of rows of tiles, so there is no count pass | bin: bicycle 33 → 18, synth_big 30 → 19; project +2 to +9. Total: knock 426 → 417, synth_big 344 → 334 | yes |
| default to the uncapped region (q < 2 ln(255 o), no cap at 9) | 1 thread: bicycle +1%, synth_big +2%, saint-germain +10%, hornedlizard +12%. Against ref-double, mean error 10–30× smaller; saint-germain worst pixel 55 → 8 (camera 0) | yes, as the default; capped stays an option |
| SH with the three channels in one f64x4 | `cast` from f32x4 to f64x4 is lane by lane in this compiler; project +10% | **no** |
| SH in f32x4 with a guard on Σ\|c h\| | as many instructions as the scalar f64 code; project +8% | **no** |
| touch the Gaussians 32 ahead (as a prefetch) | project +5% | **no** |
| draw both vectors of a row together | raster +4–7% | **no** |
| splats gathered into depth order for the raster | sort +14–32 ms, raster +10% | **no** |
| projection chunks of 2048 Gaussians instead of 8192 | synth_small at 4 threads: project 0.85 → 0.66 ms, total 2.53 → 2.19; large scenes unchanged | yes |
| tiles 32 across × 16 down (4 vectors a row, 64-bit masks) | 1 thread: bicycle 275 → 263, saint-germain 150 → 134, knock 442 → 418; 4 threads: bicycle 79 → 74, knock 130 → 122 | superseded |
| tiles 64 × 8 | raster +15–25% | **no** |
| tiles 16 across × 32 down | against 32 × 16, 1 thread: bicycle 281 → 276, synth_big 355 → 338; 4 threads about the same | yes |
| tiles 32 × 32 (128-bit masks) | bin and project faster, raster slower; 4 threads +3–6% overall | **no** |
| 16 or 64 splats between lazy-stop checks instead of 32 | no change | no |
| raster claims one tile at a time instead of a row of tiles | synth_small at 4 threads: raster 1.26 → 1.13; large scenes unchanged | yes |
| fix: the sort read the bounds of the keys from the workers it was given, which is only worker 0 below 100k splats | before the fix, synth_small at 3–4 threads was off by up to 178 levels, because the chunks had gone to other workers. The gate caught it. The bounds are now folded into worker 0. | yes (bug) |

Useful lanes: bicycle draws 37.9M lanes of 113.6M (33%), saint-germain 62.2M of 91.8M (68%).
In an ablation with a trivial draw, the bicycle raster went from 193 to 166 ms. So the control
around a draw, not the arithmetic, is what dominates.

### Round two

Times are 1 thread pinned to one CPU, camera 0, the lower of the medians of several
invocations that alternate A and B in the same minute, in ms. The load was below 1, but times
still drift by 5–10% from one minute to the next, so only A/B pairs taken together are
compared. "Same bytes" means the pictures did not change.

| change | effect | kept |
|---|---|---|
| SH basis (the 16 functions of the direction) for 4 Gaussians at once in f64x4, instead of per lane with a scalar sqrt and divide | project: bicycle 80 → 71, synth_big 135 → 124; same bytes | yes |
| opacity folded into the exponent (`fade`, above), and the rows a splat reaches kept as one u64 per column of vectors, so the group setup no longer spreads a mask | raster: bicycle 136 → 126, saint-germain 89 → 82 | yes |
| the closures of the sort and bin copy what they capture into locals | the captures were reloaded through two pointers at every element, as the stores might alias them. sort: bicycle 21.9 → 17.5, synth_big 49 → 36 | yes |
| radix digits of up to 12 bits instead of 11 | bicycle's 24 key bits now take 2 passes: sort 21.7 → 15.9; same bytes | yes |
| SH sums in two halves (two sets of accumulators) | project: bicycle 80.9 → 77.7 | yes |
| tiles 16 × 64 (128 vectors, 16 KB) instead of 16 × 32 | pairs: bicycle 2.07M → 1.78M; bin −3 ms, raster about the same; total −1.5 to −5% | yes |
| tile ranges of a box worked out in f64x4 | project −1 to −3%; same bytes | yes |
| radix digits of up to 8 bits | mixed, no better | **no** |
| always two groups of 8 rows set up together | no change | **no** |
| double-buffered copy of the next 32 splats | no change | **no** |
| SH in f32 with a guard (again, with the vector basis) | no gain in project | **no** |
| `Splat` aligned to 64 bytes | no change | **no** |
| gather of the `Place`s fused into the last radix pass | sort: bicycle 13.7 → 18.2 | **no** |
| tiles 16 × 48 | the same as 16 × 64 | **no** |
| skip a group whose rows have all stopped, before setting it up | within noise | **no** |
| three sets of SH accumulators | within noise | **no** |
| write-combined radix scatter (13-bit digits through per-digit buffers of a cache line) | sort: bicycle 15.7 → 21.9, synth_big 38 → 47 | **no** |
| vectors of 4 × 2 pixels instead of 8 × 1 | simulated on probed bicycle tiles: 8–30% fewer vectors, but the setup and masks of 2-row vectors cost more than that saves | not built |
| AVX-512 (f32x16) | the compiler emits AVX2 only; f32x16 is two ymm, which is "both vectors of a row together" above. AVX-512 would need an `asm fn`, and builds that are not proved run its reference body | not possible |

Where the time goes now (gdb PC sampling, bicycle camera 0, 1 thread): in raster, the draw loop
is 45–50%, the group setup about 20% and the copy of the next splats 5–14%; in project, the SH
sums are 28–35%, the rest of the per-lane scalar code about 30% and the vector geometry about
25%. The splats are not small: on probed bicycle tiles a (splat, tile) pair has 21–70 useful
lanes, so a separate path for splats of a few pixels has little to work on. Of the lanes the
rasterizer evaluates, 54% are outside the splat's region on bicycle, 53% on synth_big and
22–34% on the other scenes.

Work counts with 16 × 64 tiles (mean of cameras 0 and 1; N_eval and N_blend as above, which
barely move): pairs synth_small 41k → 36k, bicycle 2.13M → 1.84M, hornedlizard 1.17M → 1.04M,
saint-germain 1.20M → 1.00M, knock 3.32M → 2.94M, synth_big 2.46M → 2.32M.

What might pay next, as round two saw it:

- The library's casts between f32 and f64 vectors, and between floats and integers, go lane by
  lane, and there is no `to_bits` on a vector. Vector versions would let `ln` (for reach and
  fade) and the f32 stores of `project` run 4 at a time; `ln` alone is about 2% of project.
- Half the lanes evaluated on bicycle and synth_big are outside the region. Most are on the
  edges of a row's span, so a narrower edge vector (f32x4 for the last 4 pixels) could cut
  them, if its mask costs less than it saves.
- The group setup (about 20% of the raster) is per splat and per 8 rows; splats that reach only
  a few rows of a tile pay all of it.
- AVX-512 needs the compiler to emit it.

### Round three

The spec's view direction (the first task of this round), the strict contract after the spec's
merge, then more speed. Times as in round two: 1
thread pinned to CPU 0, the lowest of the medians of 3 or 4 invocations that alternate the
builds in the same minute, camera 0, in ms; the other agent's load moved the absolute numbers by
up to 15% between minutes, so only builds timed together are compared. Raster changes below are
"same bytes" unless noted: every picture of the gate is the same as before them.

| change | effect | kept |
|---|---|---|
| view direction Rᵀm/\|Rᵀm\| from the camera-space centre m, in both paths of `project`, and no `eye` in `View` (FACT direction) | project: bicycle 64.9 → 63.9, synth_big 121.4 → 120.9, knock 118.0 → 116.4, which is noise. 13 of the 26 pictures change, each in 1 to 5 channel values by 1 level; the gate still passes, with 1 to 4 pixels more or fewer off by 1 from the oracle | yes (spec) |
| contract: `render` states `picture (strict (1 ÷ 1000))`; a new `render_capped` states `standard (1 ÷ 1000)` for the capped mode; the scalar `project` (unused) caps at 9 only in the capped mode, as `project_all` does | no code path of the demo changes; the argument is in The rules | yes (spec) |
| the arrays of a splat's rows (`lines`, `spans`, `bases`) made once per tile instead of once per (splat, tile) pair, where they were filled with zeros each time (24 stores of 32 bytes a pair) | raster: bicycle 125.1 → 123.3, saint-germain 81.0 → 79.2, synth_big 133.6 → 132.2 | yes |
| each group of 8 rows set up and then drawn at once, so that nothing is kept between groups | raster: bicycle 125 → 148. The draw loops compiled as before; the cause was not found | **no** |
| one loop over both columns of vectors for a splat's first 32 rows, so that a pair has one loop exit instead of two | raster: bicycle 129.5 → 135; the index arithmetic per vector costs more than the exit saves | **no** |
| the splat's colour made into vectors once per pair rather than in each `draw` | raster: bicycle 133.2 → 131.3 | yes |
| the harmonics' array kept between batches of 4 Gaussians, not zero-filled | project: bicycle 64.0 → 62.4, synth_big and knock unchanged: within noise | **no** |
| splats copied in 64 at a time, the lazy-stop look every 64 | raster −4 to −7%, but half of that is the later look, which stops pixels later and moves them further from the reference | **no** (a later stop) |
| splats copied in 64 or 128 at a time, the look still every 32 | with the two rows above, raster: bicycle 125.1 → 122.5 (64) → 120.2 (128), synth_big 133.9 → 128.8 → 126.3 | yes, 128 |
| the copy's buffer kept in the worker, so a tile does not fill 8 KB before it starts | no change | **no** |
| `develop` clamps and scales in f32x8 and only converts lane by lane | raster: bicycle 127.8 → 126.3, saint-germain 82.9 → 81.5 | yes |
| (measurement) the look every 128 splats | raster: bicycle −3%, saint-germain +3.5% (stops later) | measurement |
| the lazy-stop look only at vectors drawn since the last one (FACT stop) | raster: bicycle 123.4 → 119.8, hornedlizard 84.7 → 81.1, synth_big 133.6 → 123.3, saint-germain 77.2 → 76.6 | yes |

Together (best of 3, camera 0, 1 thread): bicycle 217.6 → 206.7 ms (raster 127.7 → 116.2),
knock 348.6 → 343.2 (raster 208.5 → 199.7); 2 threads, bicycle 117.1 → 111.7.

Where the time goes, bicycle camera 0, 1 thread:

- gdb PC sampling (400 samples) early in the round: raster 55%, project 32%, sort and
  bin 14%. In the raster about 13% of the samples sat on the loads of the splat copy, that is,
  on cache misses: the 937k splats are 60 MB, read in an order set by depth.
- Ablations of the raster, which never stop early since nothing is drawn: the copy, the loop and
  the rows of each pair took 36 ms; with the group setup and vector masks, 63 ms; the full
  raster 128 ms. With a `draw` that only adds one vector, 113 ms. So the arithmetic of a draw is
  about a tenth of the raster; the rest is control around it and memory.
- Counted: on bicycle 1.17M of the 14.7M vectors drawn (7.9%) are rows that one 8-lane window
  shifted to start at the region's first column would cover instead of two (synth_big 9.5%,
  saint-germain 2.9%, hornedlizard 2.6%). With a draw at a tenth of the raster that is under 1%,
  before the cost of choosing the window, so it was not built. Nor were 4 × 2 vectors, for the
  same reason.

What might pay next:

- The splat copy waits on memory. The language has no prefetch, and a load that misses holds up
  retirement, so the copy can only be made earlier by a prefetch instruction or by making the
  splats used by neighbouring tiles lie near each other in memory.
- Projection is about a third of the time at one thread. Its SH sums convert 48 f32 coefficients
  to f64 one at a time; a vector convert (the library's `cast` is lane by lane) would cut that.
- Binning scales least (12.2 → 8.2 ms from 1 to 2 threads on bicycle): every thread reads every
  place to find those of its band of rows. Splitting the places by band in the gather after the
  sort would let each read only its own.


### Round six: m by compensated sums (FACT centre)

`project` and `project_all` compute m = R·pos + t with `exact_row` / `exact_row4`, as plain does,
instead of a plain f64 sum; nothing downstream changed.

- `bench/tools/cex.py check … fast`: `loud` 128 → 0 (only 0 allowed) and the new `dim`
  (background 0, so `render` itself draws it) 162 → 160 (159..161 allowed); tile, eye and needle
  still pass (needle 247 → 242).
- Gate at 1 and 2 threads: 52 of 52 within 1 level; none of the 26 pictures changed by a byte.
- Time, A/B alternated with the old binary, 10 runs of 7 repeats each per cell, CPU 2 for one
  thread and CPUs 2–3 for two, with another agent's builds on CPUs 0–1 (so ±5 % noise between
  rounds): best of the bests, old → new.

| scene | threads | project (ms) | total (ms) |
|---|---|---|---|
| bicycle | 1 | 65.51 → 67.77 (+3.4 %) | 213.37 → 212.50 (−0.4 %) |
| bicycle | 2 | 33.75 → 35.15 (+4.1 %) | 110.69 → 113.19 (+2.3 %) |
| knock-community-hall | 1 | 97.47 → 100.16 (+2.8 %) | 353.56 → 356.53 (+0.8 %) |
| knock-community-hall | 2 | 50.73 → 51.21 (+0.9 %) | 187.69 → 188.54 (+0.5 %) |
| synth_big | 1 | 112.97 → 120.87 (+7.0 %) | 286.97 → 294.73 (+2.7 %) |
| synth_big | 2 | 63.06 → 66.37 (+5.2 %) | 161.44 → 164.42 (+1.8 %) |
| synth_small | 1 | 1.10 → 1.10 (0 %) | 4.77 → 4.67 (−2.1 %) |
| synth_small | 2 | 0.63 → 0.63 (0 %) | 2.88 → 2.90 (+0.7 %) |

- A cheaper variant that compensates only m.x and m.y (m.z as before) could not be told from
  this one in a three-way alternation (both within ±5 % of each other in every cell), so it was
  not kept: m.z's rounding is relative 10⁻¹², which the end-on needle's gain turns into about
  10⁻⁶ in α, and the full version leaves nothing to argue about.

## Projection proof

`Stands` (`specs/Tiles.antt`) for the splats of `project` and `project_all`: the plan, the
budget, and the state. Started 2026-12-20 23:42 UTC on branch `proof-fast` (worktree, CPUs 2–3).

### The identity

For exact fields, Σ = [[a, b], [b, c]] with c > 0 and det = a c − b² > 0, s = b / c,
iw = c / det, ic = 1 / c, and d = (dx, dy):

    (dx − s dy)² · c / det + dy² / c
      = (c dx² − 2 b dx dy + b² dy² / c) / det + dy² / c
      = (c dx² − 2 b dx dy + a dy²) / det            (b² / c + det / c = a)
      = dᵀ Σ⁻¹ d.

The spec's splat has a' = c / det, b' = −b / det, c' = a / det (`project`'s `inverse`), and
`distance` is a' dx² + 2 b' dx dy + c' dy², the same. Its centre x = fx u + cx − 1/2 is fast's
`x` exactly (both with the −1/2), so `fq s px py` with exact fields is `distance sp px py`, and
`fα` with exact fade 8 fade = ln o is `alpha ceiling sp` (both clamp at the ceiling, from below
at 0 only in `fα`, which changes nothing as exp > 0).

### Where the error comes from, and what it costs (relative to q, unless said)

The perturbation of q by Σ's entries is not the hazard it looks like, because det is not
a c − b² of the rounded entries. With det from the rows by Lagrange's identity, an error Δb in b
moves q by 2 Δb · dy · (dx − s dy) / det, and |dy| ≤ √(q c), |dx − s dy| ≤ √(q w), so
|Δq| ≤ 2 q Δb / √det. With |Δb| ≤ 3u |a1| |a2| and det ≥ 0.3 (|a1|² + |a2|²), that is a relative
2u √(|a1| |a2| / 0.6): the √(A + C) amplification of plain's ceiling, about 10⁻¹⁰ at `Modest`'s
largest S Z. The pieces:

| source | how big | bound used |
|---|---|---|
| the centre m = R p + t (`exact_row`, FACT centre) and x = fx u + cx − 1/2 | half an ulp of m; then u = mx / mz, fx u, + cx: 4–6 ulps of \|x\| + \|cx\| px | plain's δ: 7.8·10⁻⁸ px at `Modest` (B_p = 2²³), Δq ≤ 4δ(1 + q) + 16δ² |
| the rows a1, a2 (Jacobian, Rᵀ through `rotation`/`times`, scale) | a few ulps of S\|j\| per coordinate | plain's δr / ρ: ρ ≤ 1.31·10⁻⁷ at `Modest` |
| a, b, c, det (dot products; Lagrange's sum of squares and positives) | 3u of \|a1\|², \|a1\|\|a2\|, \|a2\|²; det relative 6u (nothing cancels) | above: ≤ 10⁻¹⁰ |
| s = b / c (f64), w = det / c, iw = c / det, ic = 1 / c | one rounding each, then iw, ic to f32: relative 2⁻²⁴ | fq's two terms are ≥ 0, so relative 2⁻²⁴ + 4u of q |
| fade = (ln(255 o) − ln 255) / 8 in f32 | \|fade\| < 0.7: half an ulp ≤ 2⁻²⁵ (measured 2.98·10⁻⁸), ×8 in the exponent | relative 2.4·10⁻⁷ of α |
| `ln` on [1, 256) | atanh series to t¹¹, t ≤ 1/3: measured 1.07·10⁻⁷ (`wt/lnerr.py`); a bound of 1.5·10⁻⁷ is easy (2t¹³/13 / (1 − t²) + roundings) | relative 1.5·10⁻⁷ of α |
| reach = 2 ln(255 o) (or 9) in f32 | 3·10⁻⁷ + 2⁻²⁴·12 absolute | only the threshold clauses, which have ε = 10⁻³ |
| colour (SH in f64 with FMA, then f32) | relative 2⁻²⁴ + direction 10⁻¹⁰ (FACT direction) × 20 × 4096 | ε while every channel is ≤ 16384 |

**Budget against 10⁻⁶ on α.** α = o e^(−q/2) moves by at most (1 + q) e^(−q/2) / 2 ≤ 0.607 times
a q error of the form η (1 + q). With η = (2ρ + 4δ(1 + η) + 16δ² + 2⁻²⁴ + 6u) at `Modest`'s
constants (plain's numbers, without plain's axis shares κ, τ, ℓ, which fast does not have):
η ≈ 2.6·10⁻⁷ + 3.1·10⁻⁷ + 6·10⁻⁸ ≈ 6.3·10⁻⁷, so 0.607 η ≈ 3.8·10⁻⁷; plus fade and `ln`, 2.4·10⁻⁷
+ 1.5·10⁻⁷ of α ≤ 0.99, 3.9·10⁻⁷. **Total ≈ 7.7·10⁻⁷ < 10⁻⁶**: it closes, with about 20 % to
spare, if the proofs reach plain's constants for ρ and δ (plain needed four rounds of tightening
to get there). If they don't, the tolerance that closes with plain's first constants (round 13,
ρ about 10× larger) would be 5·10⁻⁶; I would ask for 2·10⁻⁶ only if the ρ share stays above
2·10⁻⁶. No change to Tiles.antt is proposed yet.

Under today's `Tame` alone (no `Modest`), the α clause is presumably false at the corners, as
plain's `form` is (plain/NOTES.md, rounds 9 and 14): ρ grows with S Z, which `Tame` lets reach
about 10¹⁰. So the α clause and the two reach clauses (which need q to a relative 10⁻³ near
reach, also beyond `Tame`'s corners) take `Modest camera g` as a premise. Existence needs only
m.z ≠ 0, fx ≠ 0, fy ≠ 0 and a c − b² ≠ 0 (det > 0.09), so it holds under `Tame`. The colour
clause holds under `Tame` only where every channel is ≤ 16384 (f32's half-ulp is ε at 16777):
`project_all` returns `bright` for that (result.3), and the scalar `project` returns nothing, so
its colour clause needs the channels' bound as a premise (`project` is not called by `render`).

### Lemmas

Plain's proofs are not importable from fast, and most of them are stated over plain's `needs`
(its code), so they are a guide, not a library. Generic ones that fast needs, to move to `facts`:

- conic: the identity above (new, `facts/specs/Sheared.antt`), plain's `gram_perturb`,
  `inverse_perturb`, `rows_share` and `real_inverse`, `by_squares` (ray_tracer lemmas already);
- centre: `facts/specs/Sums.antt` has `two_sum_steps`, `f32_product_real`, `sum_relative` (FACT
  centre); plain's `centre_of_magnitudes` and `shift_near`;
- colour: plain's `Hues`/`Shading` harmonics bounds (`harmonics_move`, `weigh_moves`,
  `shade_moves`, `unit_close`), which are about the spec's harmonics and move as they are; the
  per-operation contracts of `shade` are fast's own (FMA chains like plain's);
- reach: new, `ln`'s bound (series remainder and roundings) and the threshold facts
  (`facts/specs/Footprint.antt`'s `faint` covers the far side);
- exp/clamp: `alpha` vs `fα` is exact algebra once 8 fade ≈ ln o.

### Order of work

1. `project` (scalar): contracts on `two_sum` and `exact_row` (from `two_sum_steps`), `vector`,
   `dot`, `unseen`, `rotation`/`times`, `ln`, `shade`; then `ensures stands` clause by clause:
   existence and colour, the centre, the conic, reach and fade.
2. `project_all`: the same lane by lane, a loop invariant for its kept splats, `stage`, and room
   for the other agent's bookkeeping clauses (relayed later).

### State (round 1 of the projection proof)

`dev-wt.sh --only project` leaves two goals: `project`'s `stands` (stated, open) and
`project_all`'s `stage` (open, as before). Everything else in project.rt is proved:

| goal | state | how |
|---|---|---|
| `two_sum`, `exact_row` (and their calls) | proved | TwoSum, exact f32 products (`facts/specs/Sums.antt`) |
| `v3`, `vector` (`Widens`) | proved | casts of f32s are exact |
| `view` (`Sane`, `ViewOf`, `Limits`) | proved | `widened_same`; the clamp limits by `limit_close2` (moved to `facts/specs/Limits.antt`) |
| `unseen` (plain's `Unseen`, for any camera the view is of) | proved | plain's proof, the view's rows as the camera's (`same_est`) |
| `rotation` (`Rotates`: nine entries within 2⁻⁴⁶) | proved | plain's `unturn` steps |
| `times` (`Turned`: Rot(q)ᵀ v within 2⁻⁴⁵ (\|v\| + 1)) | proved | three products and two sums of `Entry` estimates, each coordinate of v counted with size \|vᵢ\| + 1/3 (first stated at 2⁻⁴³, with + 1 per coordinate) |
| `project` `exists` | proved | m.z passed 0.2 and is the depth within 2⁻³⁸; facts' `projects` |
| `project` `centre` (`Placed`: x, y within 10 ulps of \|x\| + 2¹⁷), under `Tame` only | proved | `centre_real` / `centre_float` (relative errors, `abs_scaled`) |
| `project` `stands` (`Stood`, given `ViewOf`, `TameCamera`, `Modest`, `Unsaturated`) | open | see below |
| `project_all` `stage` (`Projected`) | open | not started: needs the loop invariant and `Sized`, i.e. row bounds |

How `Stands` is stated for the scalar path: `ensures stands { result ≡ true → (camera) →
TameCamera camera → ViewOf view.now camera → Modest camera g.now → Unsaturated splat.new → Stood
camera view.now.degree g.now splat.new }`, with `Modest` from model/specs/Tame.antt since the merge
of main's tightened `Tame` (d09c9b105). `Stood` is `Stands` for one Gaussian before the scene's
index is known, and `stands_of` (specs/Projection.antt) turns it into `Stands` given `gaussian
scene i g`. `Modest` is a premise, not a `requires`, so no call site has to show it (scalar
`project` has no callers). `Unsaturated` (each stored channel at most 16384) stands in for
`project_all`'s `bright` flag. Of `Stood`'s clauses, existence is proved separately (`exists`);
the centre, which the α clause needs, is proved (`centre`); the colour, the α clause and the two
reach clauses are not yet.

What remains for `stands`, in order (each a lemma in proofs/Projecting.antt like `centre_float`):
1. the Jacobian rows. The lemmas are proved: `kx_real` (kx within 8 ulps of F K, plus 2⁻⁶⁰),
   `clamp_real` (the clamped u within 2⁻⁴⁵ of the spec's clamp, which is at most 6, from `Limits`,
   `TameCamera`'s W ≤ 8 F and u within e (1 + |U|), e ≤ 2⁻⁵⁰), `jentry_real` / `jentry_float`
   (each entry kx (r − cu a) within F K (2 D + 256 ulps) + 2⁻⁵⁵ of the spec's F K (r − CU a)). What is
   left is wiring them in `stands` (the float clamp by `Is-clamp`, now in facts/specs/Steps.antt,
   as plain's Skips does, and u's e from `centre_float`'s steps);
2. a1 = scale ⊙ `times`(u1): `Turned` (now 2⁻⁴⁵) for Rot(q)ᵀ of the float row, `turn_close`
   (proved: Rot(q)ᵀ of a row error E is within 2 E per coordinate, by q's norm; facts'
   `turn_moves` would give 51 E, which the budget can't afford), then the per-coordinate scale
   product;
3. a, b, c, det (Lagrange), s = b/c, w, iw, ic, and the q error, in three steps, each a proved
   lemma now: (i) the spec's q against the exact inverse Gram form of the float rows a1, a2:
   `rows_share` (moved to facts/specs/Conic.antt with `gram_perturb`, `pd2`, `inverse_perturb`;
   `rows_squares` puts the rows in its form); (ii)–(iii) the stored fields against that form's
   exact S = B/C, IW = C/D, IC = 1/C (D = A C − B², which Lagrange makes det's exact value):
   `fields_share` (ν + ν² + η (1 + ν + ν²) of q), with ν from `shear_nu2` (d² c² ≤ ν² det, d the
   shear's error with b's own rounding) or `shear_nu` + `shear_room` (b² ≤ (5/3) |b| det), and η
   from `quotient_close` (x / y from x, y relatively within α, β: 2 (α + β)) plus the f32 casts;
   `sheared` (facts) turns the fields' form into the Gram form. Still to do: the float a, b, c,
   det against A, B, C, D (dot products relative 3u; det relative about u |a1| |a2|, which is
   2⁻³² at `Modest`: the cross products cancel, but det ≥ |a1 × a2|² + 0.6 |a1| |a2| absorbs
   it). Plain's `dot_wide`, `cross_coord`, `gram_det`, `det_close` do this, but over plain's
   `Dotted`; fast's `dot` has no contract yet (a contract-only change, `Dotted`-like);
4. `ln` (atanh series, FACT reach) and the fade; the reach clauses;
5. colour: `unseen` is done; the norm, `shade` (FMA chains) and plain's harmonics bounds.

The budget, redone with the proved row constants (round 2). Per coordinate of t1 = Rot(q)ᵀ u1:
`turn_close` 2 (2 D + 256 u) F K ≤ 3·2⁻⁴⁴ F K with D ≤ 2⁻⁴⁵, plus `Turned` (|u1|₁ + 1) 2⁻⁴⁵ ≤
5.3·2⁻⁴⁴ F K (|u1|₁ ≤ √3 · 6.1 F K): 8.3·2⁻⁴⁴ F K. Times the scale, s F K ≤ 2¹⁵ · 5 at `Modest`
and the near plane: 7.7·10⁻⁸ per coordinate, δ ≤ √6 · 7.7·10⁻⁸ = 1.9·10⁻⁷ over both rows. That is
ρ, so η ≈ 2ρ + 3.7·10⁻⁷ = 7.5·10⁻⁷, 0.607 η = 4.6·10⁻⁷, plus fade and `ln` 3.9·10⁻⁷: **≈ 8.5·10⁻⁷
< 10⁻⁶**, with 15 % to spare. With `Turned` at its first 2⁻⁴³ it was 9.7·10⁻⁷, too close to rely
on, hence the tightening. Rows through `turn_moves` (51 E) would not close. No change to Tiles.antt
is proposed; the fallback stays 5·10⁻⁶.

Time log (UTC, by this machine's clock): 23:42 start; 23:45 plan; 23:46 Sheared; 23:48 move of
the estimate steps; 23:51 two_sum, exact_row; 23:53 vector, view, Sane; 23:55 ViewOf; 23:58
exists; 23:59 stands stated; 00:05–00:09 the centre; 00:11 unseen; 00:13 rotation; 00:15 times;
00:19 limits (and the second move to facts); 00:22 these notes; 00:23 Is, Is-min, Is-max,
Is-clamp moved to facts; 00:24 merge of main's `Tame` (d09c9b105), `Modest` from model; 00:26
jentry_real, jentry_float; 00:27 kx_real; 00:28 clamp_real; 00:31 `Turned` at 2⁻⁴⁵, turn_close;
00:32 these notes (round 2); 00:33 scaled_real, rows_squares; 00:34 the Conic move; 00:35 u_real,
row_real; 00:36 fields_share; 00:38 shear_nu, shear_room, shear_nu2; 00:39 quotient_close; 00:40
these notes.
## Rasterizer proof

### `exp16` proved (FACT exp)

`exp16`'s `close` (`ExpClose`) is proved, with no hole and no axiom: `proofs/Fit.antt` and
`proofs/Exp.antt`. The bound proved is a relative 9.82·10⁻⁶ of e^(8y) for y from −0.5725 to 0
(10⁻⁵ is asked). The comment on `ExpClose` in `specs/Tiles.antt` still says it has no proof;
the file is shared, so it was left as it is.

- The fit. With ζ = 1.08·10⁻⁶ (the fit's own error is at most 1.0133·10⁻⁶, at y = 0):
  (1 − ζ) e^t ≤ P(t) ≤ (1 + ζ) e^t, and P(t) ≥ 0.564, for t from −0.5725 to 0 (`fit_upper`,
  `fit_lower`, `fit_floor`). e^t is replaced by Taylor's polynomial of degree 10 (error
  1.1·10⁻¹⁰ by `exp_remainder`), and P minus (1 ± ζ) times it is bounded on 40 pieces of
  radius 229/32000: on each, the polynomial is moved to the centre (`shift`, exact on the
  rationals) and bounded by its first coefficient plus the sizes of the others (`cover`). The
  whole check is one computation on the rationals, `unfold Q.computes in tt`, and it takes about
  a second. 32 pieces are not enough at this ζ; 40 leave 2.5·10⁻⁸ to spare.
- The FMAs (`chain`). Each FMA result is rounded within half a step of a binade that a bound
  on its exact value fixes (`fl_error_in_binade`): below 1/4, 1/2, 1 and 1, so 2⁻²⁷, 2⁻²⁶,
  2⁻²⁵, 2⁻²⁵. Carried through the Horner steps (times |y| ≤ 0.5725 each), p is within
  5.317·10⁻⁸ of P(y), a relative 9.43·10⁻⁸ since P ≥ 0.564. Using u·|x| for each FMA instead
  (`fl_error`) would double this and break the budget.
- The squarings (`lane`). Each is normal, so within a relative 2⁻²⁴ (`fl_error_normal`). With
  E = e^y, p lies in [1 − 1.1743·10⁻⁶, 1 + 1.1743·10⁻⁶]·E, and each squaring maps lo, hi to
  (1 − u) lo², (1 + u) hi²; after three, r lies within 9.82·10⁻⁶ of E⁸ = e^(8y)
  (`exp-whole-mul`).

Prover lessons from this part:

- `linear` (`Rattle.lemmas.specs.Linear`) reads `𝟘`, `𝟙`, `whole n` and `rat (n // d)` as
  numbers; `lin` of `RattleFloats.Solve.Real` reads none of them, and fails with
  `NotByTheseFacts` on goals that hold. Use `linear` at the reals. Its `atom` is a constructor
  of its own `Term`: import `atom` from `Linear`, and `ring`'s atom under another name.
- A polynomial bound over an interval is cheap as a rational computation: `abbrev` functions on
  `List ℚ`, `Q.reduce` in each step (fractions are not kept in lowest terms), and
  `T (check …)` proved by `unfold Q.computes in tt`. A check of 40 × 3 shifted polynomials of
  degree 10 takes about a second.
- `real (of_bits binary32 N) ≡ rat (a // b)` is `refl` under `unfolding val`, and so is
  `rat (unit_error binary32) ≡ rat (1 // 16777216)`.
- `rat-neg` of `reals.Field.RatField` names the field's `neg` on ℚ, which `rw` does not match
  with `Q.neg`; `unfold operations ℚ_field in rat-neg ℝ q` gives it with `Q.neg`.
- `leb→≤ _ _ ok` often can't infer the two numbers; write them.

### `draw` lane by lane (`Drawn`, proved)

`draw` now ensures `Drawn` (`specs/Tiles.antt`): vector k's lanes each take one `DrawStep`
from the lanes of dx, scale, base and the colours, and every other vector of `left`, `red`,
`green`, `blue` is as it was. `DrawStep` is the lane's f32 steps: dx², the test dx² < span, the
FMA for y, exp16's `ExpClose` lane, α = min(e, 0.99) inside and 0 outside, the weight α·left,
the three channel FMAs and left − weight. It is what a per-lane `Shown` invariant of `draw_all`
takes from each call. Proved in `proofs/Lanes.antt`. A contract-only change: the demo binary is
byte-identical (`cmp`). Tiles.antt gained two import lines at its top (`lt`, `true`/`false`),
since AnTT takes `from` lines only there.
