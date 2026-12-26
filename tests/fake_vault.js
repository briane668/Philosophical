// Replaces the key and OpenAI inside the page. Cites the first passage offered.
Object.assign(vault, {
  ready: () => true,
  embed: async () => { throw new Error('offline'); },
  generate: async body => {
    const sent = JSON.parse(body.messages[1].content);
    window.lastSent = sent;
    return {topic:'life', evidence_id:Object.keys(sent.evidence)[0], translation:'先看清楚這件事。',
      support:'這件事不容易。', view:'放在你這件事上，先做眼前這一步。', question:'你想從哪裡開始？', ...window.fakeDraft};
  }
});
personalModel(true);
