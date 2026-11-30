import { describe, it, expect } from 'vitest';
import { generateComplaintId } from '../utils/idGenerator';

describe('ID Generator Tests', () => {
  it('generates IDs adhering to the FMC-YYYY-XXXX format', () => {
    const id = generateComplaintId();
    expect(id).toMatch(/^FMC-\d{4}-\d{4}$/);
  });

  it('generates distinct IDs on consecutive invocations', () => {
    const id1 = generateComplaintId();
    const id2 = generateComplaintId();
    expect(id1).not.toBe(id2);
  });
});
