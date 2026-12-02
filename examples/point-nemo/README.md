# Example: Point Nemo

Point Nemo, in the South Pacific, is the spot in the ocean farthest from land: about 2,688 km from the nearest island
in three directions. The nearest people may be in orbit overhead, and the emptiness is why spacecraft are brought down
nearby: Mir in 2001, and, in NASA's plans, the International Space Station.

- 7 scenes, 69 seconds, 4 chapters: two maps (the point, the three nearest islands), two 3D scenes (the space
  station overhead, Mir's fall; not to scale) and fact cards
- a British English voice (`bf_emma`), to show a second voice
- every number on screen backed by a quote from NOAA or NASA

```bash
citefilm validate examples/point-nemo/spec.yaml
citefilm build examples/point-nemo/spec.yaml
```

Chapters:

```
0:00 The point
0:10 The nearest land
0:23 Overhead
0:33 Where spacecraft fall
```

Sources: NOAA National Ocean Service, *Where is Point Nemo?*, https://oceanservice.noaa.gov/facts/nemo.html; NASA
Earth Observatory, *An Unlikely Eye on Orbiting Objects* (2016); NASA, *Space Station Facts and Figures*; NASA,
*20 Years Ago: Space Station Mir Reenters Earth's Atmosphere* (2021); NASA, *International Space Station Transition
Report* (January 2022). Full links in [`spec.yaml`](spec.yaml). The rendered film is attached to the releases.
