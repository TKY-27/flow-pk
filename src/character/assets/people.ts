/** Different people who do the same job, so that a group never looks like copies of one. */
export const PEOPLE: Readonly<Record<'warden' | 'interceptor' | 'marksman', readonly string[]>> = {
  warden: ['warden', 'warden_b', 'warden_c', 'warden_d'],
  interceptor: ['interceptor_b', 'interceptor', 'interceptor_c', 'interceptor_d'],
  marksman: ['marksman'],
};
