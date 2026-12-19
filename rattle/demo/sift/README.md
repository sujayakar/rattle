# sift

A small crate that shows the Rattle toolchain working end to end. It is the example from [the Rattle skill](../../../skills/rattle/SKILL.md): `small` keeps the items below a limit, `find` searches a slice, and both carry contracts that the compiler proves.

From the `rattle/` folder:

```sh
bazel run //demo/sift:sift.dev   # recheck the proofs as you edit, in about 2 seconds
bazel build //demo/sift          # the full build, which gives a verdict
```

To see the prover refuse a bug, change `x < limit` to `x <= limit` in `src/lib.rt`. Both commands then report that `small`'s loop invariant isn't preserved.
