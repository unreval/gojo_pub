// types/message.ts
// 把 Message 类型抽到这里，单聊页、通用聊天页、VoiceCallModal 都从这里 import，
// 避免 VoiceCallModal 反向 import 聊天页造成循环依赖。
import type { PendingTransaction } from '../components/PendingTransactionCard';

export interface Message {
  id: string;
  role: 'user' | 'gojo';
  text: string;
  subtitle?: string;
  time?: string;
  timestamp?: number;  // epoch ms，用于时间分隔条
  imageUri?: string;
  senderId?: string;
  senderName?: string;
  // ★ 记账升级：LLM 检测到消费/收入时用这两个字段承载确认卡数据
  pendingTx?: PendingTransaction;
  pendingStatus?: 'pending' | 'saved' | 'dismissed';
  /** 服务器 chat_messages.id。没有表示还只在手机上。 */
  serverId?: number;
  /** 发送没成功。点气泡下的「发送失败」重发。 */
  failed?: boolean;
  /** 服务器上的图片地址，例如 /chat/images/1。 */
  imageUrl?: string;
}