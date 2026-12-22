/** The one WebGPU device, shared by three.js and the renderer's own passes. */
export async function createDevice(): Promise<GPUDevice> {
  const adapter = await navigator.gpu?.requestAdapter({ powerPreference: 'high-performance' });
  if (!adapter) throw new Error('WebGPU is not available in this browser');
  if (!adapter.features.has('texture-compression-bc')) throw new Error('This GPU does not support BC texture compression');
  const wanted: GPUFeatureName[] = ['texture-compression-bc', 'timestamp-query', 'indirect-first-instance', 'float32-filterable', 'rg11b10ufloat-renderable', 'shader-f16', 'subgroups', 'depth32float-stencil8', 'depth-clip-control'];
  const limits = ['maxStorageBufferBindingSize', 'maxBufferSize', 'maxSampledTexturesPerShaderStage', 'maxStorageBuffersPerShaderStage', 'maxColorAttachmentBytesPerSample', 'maxStorageTexturesPerShaderStage'] as const;
  return adapter.requestDevice({
    requiredFeatures: wanted.filter((f) => adapter.features.has(f)),
    requiredLimits: Object.fromEntries(limits.map((l) => [l, adapter.limits[l]])),
  });
}
