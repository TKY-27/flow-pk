/** Runs the kernels on the audio thread. All control is by AudioParam, so offline renders are deterministic. */
import { Aeolian, Cloth, Friction, Master, Rotor, Wind, type Kernel, type MachineKind } from './dsp/kernels';

declare const sampleRate: number;
declare class AudioWorkletProcessor {
  readonly port: MessagePort;
}
declare function registerProcessor(name: string, ctor: new (options: { processorOptions?: Record<string, unknown> }) => AudioWorkletProcessor): void;

type Options = { processorOptions?: Record<string, unknown> };

/** One source node around a kernel. `alive` = 0 lets the browser collect the node. */
function source<K extends string>(name: string, params: Record<K, number>, make: (rate: number, options: Record<string, unknown>) => Kernel<K>): void {
  const names = Object.keys(params) as K[];
  registerProcessor(
    name,
    class extends AudioWorkletProcessor {
      static get parameterDescriptors() {
        return [...names.map((n) => ({ name: n as string, defaultValue: params[n], automationRate: 'k-rate' })), { name: 'alive', defaultValue: 1, automationRate: 'k-rate' }];
      }
      private readonly kernel: Kernel<K>;
      private readonly values = { ...params };
      private readonly spare = new Float32Array(128);
      constructor(options: Options) {
        super();
        this.kernel = make(sampleRate, options.processorOptions ?? {});
      }
      process(_: Float32Array[][], outputs: Float32Array[][], input: Record<string, Float32Array>): boolean {
        for (const n of names) this.values[n] = input[n]![0]!;
        const out = outputs[0]!;
        this.kernel.process(out[0]!, out[1] ?? this.spare, this.values);
        return input['alive']![0]! > 0.5;
      }
    },
  );
}

const seed = (o: Record<string, unknown>): number => Number(o['seed'] ?? 1);
source('flow-wind', { speed: 0, angle: 0, gust: 0.4, edge: 0 }, (rate, o) => new Wind(rate, seed(o)));
source('flow-aeolian', { speed: 0, diameter: 0.01, length: 2, count: 3 }, (rate, o) => new Aeolian(rate, seed(o)));
source('flow-friction', { speed: 0, load: 0, grain: 300, width: 0.4, grit: 1, rub: 0.5, centre: 1200, ringHz: 200, ring: 0, squeal: 0 }, (rate, o) => new Friction(rate, seed(o)));
source('flow-cloth', { left: 0, right: 0, torso: 0, flap: 0 }, (rate, o) => new Cloth(rate, seed(o)));
source('flow-rotor', { speed: 1, load: 0.5, near: 0 }, (rate, o) => new Rotor(rate, o['kind'] as MachineKind, seed(o)));

registerProcessor(
  'flow-master',
  class extends AudioWorkletProcessor {
    static get parameterDescriptors() {
      return [
        { name: 'ceiling', defaultValue: 0.86, automationRate: 'k-rate' },
        { name: 'night', defaultValue: 0, automationRate: 'k-rate' },
        { name: 'small', defaultValue: 0, automationRate: 'k-rate' },
      ];
    }
    private readonly master = new Master(sampleRate);
    process(inputs: Float32Array[][], outputs: Float32Array[][], p: Record<string, Float32Array>): boolean {
      const [l, r] = outputs[0] as [Float32Array, Float32Array];
      const input = inputs[0]!;
      if (input[0]) {
        l.set(input[0]);
        r.set(input[1] ?? input[0]);
      }
      this.master.process(l, r, { ceiling: p['ceiling']![0]!, night: p['night']![0]!, small: p['small']![0]! });
      return true;
    }
  },
);
