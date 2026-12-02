# Example: the Mars Climate Orbiter

On 23 September 1999 NASA's Mars Climate Orbiter was lost while entering orbit around Mars. The investigation board
found that one ground software file reported thruster data in pound-seconds where newton-seconds were required, so
the navigation software underestimated each thruster firing by a factor of 4.45 and the spacecraft arrived far
lower than planned.

- 10 scenes, 89 seconds, 5 chapters: fact cards, a map of the two teams, and two 3D scenes (the arrival, the planned
  and actual approach; altitudes not to scale)
- every number on screen backed by a quote from the board's Phase I Report (10 November 1999)

```bash
citefilm validate examples/mars-climate-orbiter/spec.yaml
citefilm build examples/mars-climate-orbiter/spec.yaml
```

Chapters:

```
0:00 The arrival
0:18 Two teams
0:35 The mix-up
0:58 The approach
1:15 The verdict
```

Sources: NASA, *Mars Climate Orbiter Mishap Investigation Board Phase I Report* (1999),
https://llis.nasa.gov/llis_lib/pdf/1009464main1_0641-mr.pdf; NASA Science, *Mars Climate Orbiter*,
https://science.nasa.gov/mission/mars-climate-orbiter/. The rendered film is attached to the releases.
