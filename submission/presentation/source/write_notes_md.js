// Writes ../presenter_notes.md from notes.js, so the speaker notes in the deck and the markdown never drift apart.
const fs = require('fs')
const { NOTES } = require('./notes')
const secs = NOTES.reduce((a, n) => { const [m, s] = n.duration.split(':').map(Number); return a + m * 60 + s }, 0)
let md = '# CausalTwin — SNH\'26 presentation: presenter notes\n\n'
md += `Twelve slides, about ${Math.floor(secs / 60)} min ${secs % 60} s of speaking time, inside the 6–8 minute target. `
md += 'The slides carry one idea each. The technical depth that was moved off them is here, under *Technical detail*, and the same text is stored as speaker notes on each slide of `CausalTwin_SNH26_Presentation.pptx`.\n\n'
md += 'Speak every risk number as a probability difference ("zero point four two two"), never as a percentage.\n\n'
NOTES.forEach((n, i) => {
  md += `## Slide ${i + 1}: ${n.title}\n\n`
  md += `**Takeaway.** ${n.takeaway}\n\n**Say.** ${n.spoken}\n\n**Technical detail.**\n\n${n.detail}\n\n**Qualifications.** ${n.caveats}\n\n`
  md += `**Duration.** ${n.duration}  ·  **Transition.** ${n.transition}\n\n`
})
fs.writeFileSync(__dirname + '/../presenter_notes.md', md)
console.log('total', secs, 's')
