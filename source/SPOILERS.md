# HADAL (working title) — build spec, first dive. NOT for the repo.
Quest 3 standalone VR, Godot 4.7.2 Compatibility renderer. Repo worktree: /home/claude/deep (branch `deep`). Never touch /home/claude/deadair.
No README/markdown in the repo, no credentials, don't commit or push (the lead does). Reports and file names must not give away the STORY section: the owner is the playtester.
Machine: 2 CPU cores, 7 GB RAM shared by four of you and it sometimes RESTARTS: `nice -n 10`, max -j2, save long work in resumable steps, no stray processes.
Tools as in Dead Air: godot on PATH, /home/claude/tools (sdk, ndk 28.1.13356709, godot-cpp), python3 + bpy 5.3.1. Preview tricks: /home/claude/work/{sync,view}.sh (make your OWN copy dir).

## The game
You are alone in a one-person submersible: a big glass bubble, two handles, one small screen. You DRIVE it through a real place. A woman on the radio
(Marlow, on the ship above) gives you small jobs. Bright, living shallows → drop-off → a wreck in the dark → something that isn't from here.
Lessons from the last game: there must always be something worth looking at, you're always moving, and a newcomer understands within ten seconds.
Mood: wonder first, dread second. Colour matters: the shallows are lush and sunlit so that the dark means something.

## STORY
Radio can't reach below about 200 m. Marlow is real in the shallows; deeper down she is something else using her voice. First dive only hints at it.
What lies in the sinkhole is an old, vast, still-running machine. Lifting a piece of it out of the wreck wakes it.

## Controls (GRIP ONLY)
- LEFT handle = drive: grab it and push it where you want to go. Forward/back = ahead/astern, left/right = turn, up/down = rise/sink. Springs home on release; the sub coasts and hovers.
- RIGHT handle = claw: the robot arm outside copies your hand (×2.2). Touch a thing with the claw and it takes hold; let go of the handle over the basket to drop it in.
- Overhead pull = headlights. Big knob on the dash = sonar ping. Nothing else.

## Coordinates
World: metres, Y up, sea surface y = 0, start at (0,-10,0) facing -Z. Map x -200..200, z +60..-520.
 shelf z +60..-170, floor depth 22–40, kelp forest, coral, boulders, arches, sand channels leading the eye along -Z
 drop-off z -170..-230 down to ~-118, ledges and overhang-looking walls
 plain z -230..-350 at -112..-124, silt, boulders, whale skeleton at (-70,?,-265). WRECK "Halcyon", 95 m coaster broken in two, stern half upright at
   (25,?,-290) heading 200°, bow half on its side at (-12,?,-318); spilled containers between; hole punched through the stern half from BELOW, edges bent up, melted smooth
 sinkhole centre (-35,-450), rim radius 48 at -126, walls going down past -300; ribs of black smooth metal, too regular, start showing at -170
SUB space: origin on the cabin floor under the seat; the player's eyes are always at (0,1.60,0) facing -Z. Bubble: sphere centre (0,1.42,-0.10) radius 1.05, clear from
 straight ahead round to ±105° and from the floor line up to 60° above; slim ring frames only. Rear bulkhead z +0.55. Nothing solid nearer than 0.38 m to the eyes.
 drive handle home (-0.27,1.10,-0.42), travel ±0.12 m each way; claw master home (0.27,1.10,-0.42), works in a 0.35 m box. Dash: low centre console, top ≤ 1.02, z -0.55..-0.75
 sonar screen centre (0,0.98,-0.60) dia 0.20 tilted up 50°; ping knob (0,0.90,-0.46); depth gauge left of it, air gauge right; light pull (0.16,1.98,-0.30), 0.10 m travel
 outside: arm shoulder (0.62,0.55,-1.15), upper arm 0.95, forearm 0.85, 3-finger claw; basket centre (0,0.30,-1.75) 0.7×0.45 m, visible over the dash; lamps (±0.62,2.15,-0.75)

## Looks
All materials are drawn by the lead's own shaders (unshaded, analytic light: sun through water by depth, two headlamp cones, fog by colour absorption). Deliver meshes + textures:
 vertex colour R = ambient occlusion/crevice, G = edge wear or algae/growth mask, B = random per part, A = emissive mask. UV0 real-scale tiling. Material names = texture sets
 `<name>_albedo.png` (sRGB) `<name>_normal.png` (GL) `<name>_orm.png` in textures/. CC0 sources only (Poly Haven, ambientCG), 1024², or authored.
 Visibility: ~70 m in the shallows, ~35 m deep. Whole view ≤ 450k triangles, ≤ 120 draw calls.
