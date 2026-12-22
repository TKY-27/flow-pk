#!/usr/bin/env node
// Plans the course on the current navigation map: the places of world.json if a runner can get to them, else stand-ins.
// Run it after every nav bake.   node tools/play/course.mjs [--world FOLDER]
import { writeFile } from 'node:fs/promises';
import { readWorld, root, run, worldFolder } from '../../tests/pursuit/node.mjs';

await run(async (load) => {
  const { planCourse } = await load('/src/game/course.ts');
  const { streetLevel } = await load('/src/world/places.ts');
  const { loadNav } = await load('/src/sim/nav/file.ts');
  const { map } = loadNav(await readWorld('nav.bin'));
  const course = planCourse(JSON.parse(new TextDecoder().decode(await readWorld('world.json'))), map, streetLevel(map));
  await writeFile(`${root}${worldFolder}/course.json`, `${JSON.stringify(course, null, 1)}\n`);
  console.log(JSON.stringify(course));
  if (!course.planned) {
    console.error('No way between the planned places on this navigation map: a stand-in course was written. The map or the city has a gap.');
    process.exitCode = 1;
  }
});
