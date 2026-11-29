import { boot } from '../lib/boot.js';
import '../../styles/legal.css';

boot();
if (import.meta.env.DEV) document.documentElement.classList.add('is-dev');
