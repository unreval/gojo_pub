import React from 'react';
import { ScrollView } from 'react-native';
import PendingTransactionCard, { Account } from '../PendingTransactionCard';
import type { Message } from '../../types/message';
import { Bubble } from './Bubble';

type Props = {
  messages: Message[];
  accounts: Account[];
  userId: string;
  onRetry: (message: Message) => void;
  onReplay: (message: Message) => void;
  resynthingId: string | null;
  onLongPress: (message: Message) => void;
  onStatus: (id: string, status: Message['pendingStatus']) => void;
  onSaved: () => void;
  listRef: React.Ref<ScrollView>;
};

export function MessageList({ messages, accounts, userId, onRetry, onReplay, resynthingId, onLongPress, onStatus, onSaved, listRef }: Props) {
  return (
    <ScrollView ref={listRef} contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 12, paddingBottom: 12 }} keyboardShouldPersistTaps="handled">
      {messages.map((message) => (
        <React.Fragment key={message.id}>
          <Bubble message={message} replaying={resynthingId === message.id} onRetry={onRetry} onReplay={onReplay} onLongPress={onLongPress} />
          {message.pendingTx ? (
            <PendingTransactionCard
              userId={userId}
              transaction={message.pendingTx}
              accounts={accounts}
              initialStatus={message.pendingStatus || 'pending'}
              onStatusChange={(status) => onStatus(message.id, status)}
              onSaved={onSaved}
            />
          ) : null}
        </React.Fragment>
      ))}
    </ScrollView>
  );
}
