import { isPowerEnabled } from '../lib/power.js';
import { studyPdfTick } from '../lib/study_pdf.js';
export default async function (input) {
  if (!await isPowerEnabled()) return; return studyPdfTick(input); }
