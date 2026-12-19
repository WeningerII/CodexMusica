// The exact paired transaction layout used by WorkflowSessions and its sizing fixture.
// B2's cursor is authoritative and cannot take B3's optional backup-pruning retry.
export function sweepCompletionBody(session, result, accounting) {
  if ((!session?.sweep_pass && !session?.sweep_evidence) || session.sweep_result)
    throw new TypeError('A sweep pass requires its private session and no optional backup.');
  return { session, result, accounting };
}
