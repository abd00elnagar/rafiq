// Rafiq B_cube, battery version, put together. For looking only: print the files in ../stl
// F5 shows it. Change these and press F5 again:
explode = 0;            // 0 = together, 100 = pulled apart
cut = false;            // true = cut in half to see inside
show_cabinet = true;
show_rear_housing = true;

$vpr = [72, 0, -32]; $vpt = [0, 50, 70]; $vpd = 620;
module part(file, c, m) translate([0, -m * explode * cos(15.0), m * explode * sin(15.0)]) color(c) rotate([90, 0, 0]) import(str("parts/", file, ".stl"), convexity = 10);
module halved() if (cut) difference() { children(); translate([22, -600, -50]) cube([300, 1200, 500]); } else children();

if (show_cabinet) halved() part("cabinet", [0.93, 0.88, 0.76], 0);
halved() part("screen_frame", [0.2, 0.21, 0.23], -1.3);
part("mic_clip", [0.2, 0.65, 0.7], -1.65);
part("speaker_box", [0.55, 0.6, 0.68], -2.0);
if (show_rear_housing) halved() part("rear_housing", [0.93, 0.88, 0.76], -2.9);
part("chassis", [0.3, 0.31, 0.34], -4.2);
part("foot_left", [0.2, 0.21, 0.23], 0);
part("foot_right", [0.2, 0.21, 0.23], 0);
part("screen_clamp_1", [0.2, 0.21, 0.23], -1.9);
part("screen_clamp_2", [0.2, 0.21, 0.23], -1.9);
part("screen_clamp_3", [0.2, 0.21, 0.23], -1.9);
part("screen_clamp_4", [0.2, 0.21, 0.23], -1.9);
part("amp_clamp", [0.2, 0.21, 0.23], -4.2);
part("volume_knob", [0.78, 0.77, 0.72], 0);
part("switch_disc", [0.2, 0.21, 0.23], 0);
part("screen", [0.75, 0.15, 0.12], -1.8);
part("mic", [0.45, 0.25, 0.8], -1.5);
part("speaker", [0.28, 0.28, 0.3], -2.0);
part("esp32", [0.15, 0.16, 0.2], -4.2);
part("ports", [0.8, 0.81, 0.83], -4.2);
part("amp", [0.5, 0.25, 0.8], -4.2);
part("battery", [0.2, 0.6, 0.9], -4.2);
part("charger", [0.95, 0.6, 0.1], -4.2);
part("switch", [0.7, 0.71, 0.74], 0);
part("pot", [0.8, 0.7, 0.4], 0);
part("glass", [0.03, 0.03, 0.04], -1.8);
part("face", [0.3, 0.9, 1], -1.8);
