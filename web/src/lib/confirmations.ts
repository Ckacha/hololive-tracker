import { cardPhrases, type CardInput } from './cards';

export type CardChange = 'saved' | 'paused' | 'resumed' | 'deleted';

interface Details {
  name: string;
  card: string;
  when: string;
}

const MESSAGES: Record<CardChange, ((d: Details) => string)[]> = {
  saved: [
    ({ name, card, when }) => `Hey ${name}! Your ${card} card is saved. I'll let you know ${when}.`,
    ({ name, card, when }) => `Got it, ${name}! ${card} is all set. You'll hear from me ${when}.`,
    ({ name, card, when }) => `All saved, ${name}! I'm keeping an eye out for ${card}, and I'll message you ${when}.`,
    ({ name, card, when }) => `Done! I've saved ${card} for you, ${name}. Expect a message ${when}.`,
    ({ name, card, when }) => `Okay ${name}, ${card} is ready to go! I'll let you know ${when}.`,
  ],
  paused: [
    ({ name, card }) => `Hey ${name}! I've paused ${card}. I'll stay quiet until you resume it.`,
    ({ name, card }) => `Okay ${name}, ${card} is taking a nap. Resume it whenever you want it back.`,
    ({ name, card }) => `No problem, ${name}! No more messages from ${card} until you turn it back on.`,
    ({ name, card }) => `Shh... ${card} is paused, ${name}. Just resume it when you miss me.`,
    ({ name, card }) => `Got it, ${name}! I've put ${card} on hold for now.`,
  ],
  resumed: [
    ({ name, card, when }) => `Hey ${name}, ${card} is back on! I'll let you know ${when}.`,
    ({ name, card, when }) => `Welcome back, ${card}! ${name}, you'll hear from me ${when}.`,
    ({ name, card, when }) => `And we're back! ${card} is running again, ${name}. Expect a message ${when}.`,
    ({ name, card, when }) => `Okay ${name}, I've woken ${card} up. I'll message you ${when}.`,
    ({ name, card, when }) => `Yay, ${card} is on again! I'll let you know ${when}, ${name}.`,
  ],
  deleted: [
    ({ name, card }) => `Hey ${name}, I've deleted ${card}. No more messages from that card.`,
    ({ name, card }) => `Bye bye, ${card}! That card is gone, ${name}.`,
    ({ name, card }) => `Done, ${name}! ${card} is deleted, and I won't message you about it anymore.`,
    ({ name, card }) => `Okay ${name}, I've thrown out ${card}. You can always make a new one.`,
    ({ name, card }) => `All cleaned up, ${name}! The ${card} card is deleted.`,
  ],
};

export function confirmation(change: CardChange, title: string, card: CardInput, userName: string): string {
  const options = MESSAGES[change];
  const pick = options[Math.floor(Math.random() * options.length)];
  return pick({
    name: userName.trim().split(/\s+/)[0] || 'there',
    card: `*${title}*`,
    when: cardPhrases(card, (id) => id).when,
  });
}
