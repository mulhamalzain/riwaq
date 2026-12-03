import { describe, expect, it } from 'vitest';
import { equalShares } from './TicketPay';

// M10.4: an equal split always adds up to the bill; the leftover halalas go to the first people.
describe('equal shares', () => {
  it('splits evenly when it can', () => {
    expect(equalShares(5500, 2)).toEqual([2750, 2750]);
  });
  it('puts the leftover halalas on the first people and keeps the total', () => {
    expect(equalShares(1000, 3)).toEqual([334, 333, 333]);
    expect(equalShares(1001, 4).reduce((a, b) => a + b, 0)).toBe(1001);
  });
});
