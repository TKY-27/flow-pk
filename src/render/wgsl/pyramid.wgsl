// Depth pyramid: every texel holds the farthest depth below it. Reversed depth, so farthest is the minimum.
@group(0) @binding(0) var full: texture_depth_2d;
@group(0) @binding(0) var above: texture_2d<f32>;
@group(0) @binding(1) var out: texture_storage_2d<r32float, write>;

@compute @workgroup_size(8, 8) fn first(@builtin(global_invocation_id) id: vec3u) {
  let limit = textureDimensions(full) - 1u;
  if (any(id.xy >= textureDimensions(out))) { return; }
  var d = 1.;
  for (var i = 0u; i < 4u; i++) { d = min(d, textureLoad(full, min(id.xy * 2u + vec2u(i & 1u, i >> 1u), limit), 0)); }
  textureStore(out, id.xy, vec4f(d));
}
@compute @workgroup_size(8, 8) fn reduce(@builtin(global_invocation_id) id: vec3u) {
  let size = textureDimensions(above);
  let dims = textureDimensions(out);
  if (any(id.xy >= dims)) { return; }
  // Odd sizes: the last texel also covers the leftover row or column.
  let reach = 2u + select(vec2u(0u), size & vec2u(1u), id.xy == dims - 1u);
  var d = 1.;
  for (var y = 0u; y < reach.y; y++) { for (var x = 0u; x < reach.x; x++) { d = min(d, textureLoad(above, min(id.xy * 2u + vec2u(x, y), size - 1u), 0).r); } }
  textureStore(out, id.xy, vec4f(d));
}
