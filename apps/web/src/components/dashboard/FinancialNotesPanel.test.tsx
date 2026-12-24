import { MockedProvider } from '@apollo/client/testing/react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { FinancialNotesPanel } from './FinancialNotesPanel';
import {
  APPROVE_FINANCIAL_PROPOSAL_MUTATION,
  REREVIEW_FINANCIAL_PROPOSAL_MUTATION,
  IMPORT_BANK_STATEMENT_MUTATION,
  SUBMIT_FINANCIAL_NOTE_MUTATION,
  type FinancialEventProposalData,
} from '../../graphql/financial-proposals';
import { dashboardQueryData } from '../../test/dashboard-fixtures';

const existingProposal = dashboardQueryData.financialEventProposals[0]!;

function extractedProposal(): FinancialEventProposalData {
  return {
    ...existingProposal,
    id: 'proposal-new',
    rawEventId: 'raw-event-new',
    description: 'Airport cab',
    amount: '450.0000',
    merchantName: 'Example Cabs',
    tags: ['Travel'],
    reviewComment: null,
    reviewIteration: 1,
  };
}

describe('FinancialNotesPanel', () => {
  it('approves a proposal and refreshes deterministic ledger data', async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn().mockResolvedValue(undefined);
    const approved = {
      ...existingProposal,
      status: 'APPROVED' as const,
      canonicalTargetType: 'transaction',
      canonicalTargetId: 'transaction-approved',
    };

    render(
      <MockedProvider
        mocks={[
          {
            request: {
              query: APPROVE_FINANCIAL_PROPOSAL_MUTATION,
              variables: { id: existingProposal.id },
            },
            result: {
              data: {
                approveFinancialProposal: {
                  __typename: 'ReviewFinancialProposalSuccess',
                  proposal: approved,
                },
              },
            },
          },
        ]}
      >
        <FinancialNotesPanel
          proposals={[existingProposal]}
          onChanged={onChanged}
        />
      </MockedProvider>,
    );

    await user.click(
      screen.getByRole('button', {
        name: /approve music subscription/i,
      }),
    );

    expect(
      await screen.findByText(/approved and ledger data refreshed/i),
    ).toBeInTheDocument();
    expect(onChanged).toHaveBeenCalledOnce();
  });

  it('reports when approval needs a separate duplicate decision', async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn().mockResolvedValue(undefined);
    const awaitingReconciliation = {
      ...existingProposal,
      status: 'RECONCILIATION_REVIEW' as const,
    };

    render(
      <MockedProvider
        mocks={[
          {
            request: {
              query: APPROVE_FINANCIAL_PROPOSAL_MUTATION,
              variables: { id: existingProposal.id },
            },
            result: {
              data: {
                approveFinancialProposal: {
                  __typename: 'ReviewFinancialProposalSuccess',
                  proposal: awaitingReconciliation,
                },
              },
            },
          },
        ]}
      >
        <FinancialNotesPanel
          proposals={[existingProposal]}
          onChanged={onChanged}
        />
      </MockedProvider>,
    );

    await user.click(
      screen.getByRole('button', {
        name: /approve music subscription/i,
      }),
    );

    expect(
      await screen.findByText(/moved to duplicate review/i),
    ).toBeInTheDocument();
    expect(onChanged).toHaveBeenCalledOnce();
  });

  it('extracts an informal note into the review queue', async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn().mockResolvedValue(undefined);
    const proposal = extractedProposal();

    render(
      <MockedProvider
        mocks={[
          {
            request: {
              query: SUBMIT_FINANCIAL_NOTE_MUTATION,
              variables: (variables: Record<string, unknown>) => {
                const input = variables.input as
                  Record<string, unknown> | undefined;
                return (
                  input?.note === 'Paid ₹450 for an airport cab today' &&
                  Array.isArray(input.labels) &&
                  input.labels.join(',') === 'Travel,Work' &&
                  typeof input.sourceTimestamp === 'string' &&
                  typeof input.clientRequestId === 'string'
                );
              },
            },
            result: {
              data: {
                submitFinancialNote: {
                  __typename: 'SubmitFinancialNoteSuccess',
                  proposal,
                },
              },
            },
          },
        ]}
      >
        <FinancialNotesPanel proposals={[]} onChanged={onChanged} />
      </MockedProvider>,
    );

    await user.type(
      screen.getByLabelText(/informal expense or money note/i),
      'Paid ₹450 for an airport cab today',
    );
    await user.type(screen.getByLabelText(/^labels/i), 'Travel, travel, Work');
    await user.click(
      screen.getByRole('button', { name: /create review proposal/i }),
    );

    expect(
      await screen.findByText(/note extracted into a proposal/i),
    ).toBeInTheDocument();
    expect(onChanged).toHaveBeenCalledOnce();
  });

  it('re-reviews a proposal with a comment and refreshes the queue', async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn().mockResolvedValue(undefined);
    const refreshed = {
      ...existingProposal,
      eventKind: 'REFUND' as const,
      description: 'Cab refund from Example Cabs',
      reviewComment: 'This was refunded next day.',
      reviewIteration: 2,
    };

    render(
      <MockedProvider
        mocks={[
          {
            request: {
              query: REREVIEW_FINANCIAL_PROPOSAL_MUTATION,
              variables: {
                input: {
                  id: existingProposal.id,
                  comment: 'This was refunded next day.',
                },
              },
            },
            result: {
              data: {
                rereviewFinancialProposal: {
                  __typename: 'ReviewFinancialProposalSuccess',
                  proposal: refreshed,
                },
              },
            },
          },
        ]}
      >
        <FinancialNotesPanel
          proposals={[existingProposal]}
          onChanged={onChanged}
        />
      </MockedProvider>,
    );

    await user.type(
      screen.getByLabelText(/re-review comment/i),
      'This was refunded next day.',
    );
    await user.click(
      screen.getByRole('button', {
        name: /request re-review for music subscription/i,
      }),
    );

    expect(await screen.findByText(/proposal refreshed with your comment/i)).toBeInTheDocument();
    expect(onChanged).toHaveBeenCalledOnce();
  });

  it('uploads a bank statement and queues a proposal', async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn().mockResolvedValue(undefined);
    const proposal = extractedProposal();

    render(
      <MockedProvider
        mocks={[
          {
            request: {
              query: IMPORT_BANK_STATEMENT_MUTATION,
              variables: (variables: Record<string, unknown>) => {
                const input = variables.input as
                  | Record<string, unknown>
                  | undefined;
                return (
                  input?.filename === 'statement.pdf' &&
                  input?.password === 'secret123' &&
                  typeof input?.contentBase64 === 'string' &&
                  input.contentBase64.length > 0
                );
              },
            },
            result: {
              data: {
                importBankStatement: {
                  __typename: 'ImportBankStatementSuccess',
                  proposal,
                },
              },
            },
          },
        ]}
      >
        <FinancialNotesPanel proposals={[]} onChanged={onChanged} />
      </MockedProvider>,
    );

    await user.type(screen.getByLabelText(/password/i), 'secret123');
    const statement = new File(['mock-pdf-content'], 'statement.pdf', {
      type: 'application/pdf',
    });
    await user.upload(
      screen.getByLabelText(/choose bank statement file/i),
      statement,
    );

    expect(
      await screen.findByText(/bank statement imported into the review queue/i),
    ).toBeInTheDocument();
    expect(onChanged).toHaveBeenCalledOnce();
  });
});
