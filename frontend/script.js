// Codebase Chat AI - Vanilla JS Frontend Application

// State variables
let repoUrl = '';
let indexingStatus = null;
let summary = null;
let filesList = [];
let selectedFile = null;
let activeConversationId = 'default';
let conversations = [{ id: 'default', title: 'New Conversation' }];
let conversationMessages = { default: [] };
let isStreaming = false;
let pollingInterval = null;

// DOM Elements cache
const indexForm = document.getElementById('index-form');
const repoInput = document.getElementById('repo-input');
const indexSubmitBtn = document.getElementById('index-submit-btn');
const progressContainer = document.getElementById('progress-container');
const progressStatus = document.getElementById('progress-status');
const progressPct = document.getElementById('progress-pct');
const progressBar = document.getElementById('progress-bar');
const progressFiles = document.getElementById('progress-files');
const progressError = document.getElementById('progress-error');

const repoSummaryPanel = document.getElementById('repo-summary');
const summaryTitle = document.getElementById('summary-title');
const summaryDesc = document.getElementById('summary-desc');
const frameworkList = document.getElementById('framework-list');
const summaryFilesCount = document.getElementById('summary-files-count');
const summaryClassesCount = document.getElementById('summary-classes-count');
const summaryFuncsCount = document.getElementById('summary-funcs-count');
const languagesBar = document.getElementById('languages-bar');
const languagesLegend = document.getElementById('languages-legend');

const chatListContainer = document.getElementById('chat-list');
const newChatBtn = document.getElementById('new-chat-btn');
const chatMessagesContainer = document.getElementById('chat-messages');
const chatSplash = document.getElementById('chat-splash');
const activeSuggestions = document.getElementById('active-suggestions');
const chatForm = document.getElementById('chat-form');
const chatInput = document.getElementById('chat-input');
const chatSubmitBtn = document.getElementById('chat-submit-btn');
const contextBadge = document.getElementById('context-badge');

const codeViewerPanel = document.getElementById('code-viewer-panel');
const codeViewerEmpty = document.getElementById('code-viewer-empty');
const codeViewerActive = document.getElementById('code-viewer-active');
const codeViewerFilename = document.getElementById('code-viewer-filename');
const codeViewerFilepath = document.getElementById('code-viewer-filepath');
const codeViewerCopyBtn = document.getElementById('code-viewer-copy');
const codeViewerCloseBtn = document.getElementById('code-viewer-close');
const codeBox = document.getElementById('code-box');
const fileLoadingOverlay = document.getElementById('file-loading-overlay');
const fileSearchInput = document.getElementById('file-search-input');
const treeContainer = document.getElementById('tree-container');
const fileExplorerPanel = document.getElementById('file-explorer');

// Initial setup
document.addEventListener('DOMContentLoaded', () => {
  setupEventListeners();
  renderConversations();
  lucide.createIcons();
});

function setupEventListeners() {
  indexForm.addEventListener('submit', handleIndexSubmit);
  chatForm.addEventListener('submit', handleChatSubmit);
  newChatBtn.addEventListener('click', handleCreateConversation);
  codeViewerCloseBtn.addEventListener('click', closeCodeViewer);
  codeViewerCopyBtn.addEventListener('click', copyCodeToClipboard);
  fileSearchInput.addEventListener('input', handleFileSearch);
  
  // Suggestion chips
  document.querySelectorAll('.suggestion-chip').forEach(btn => {
    btn.addEventListener('click', (e) => {
      const prompt = e.currentTarget.querySelector('.chip-text')?.textContent.trim() || e.currentTarget.textContent.trim();
      chatInput.value = prompt;
      chatInput.focus();
    });
  });

  document.querySelectorAll('.suggestion-chip-round').forEach(btn => {
    btn.addEventListener('click', (e) => {
      const prompt = e.currentTarget.textContent.trim();
      chatInput.value = prompt;
      chatInput.focus();
    });
  });
}

// ============================================
// INDEXING & STATISTICS
// ============================================

async function handleIndexSubmit(e) {
  e.preventDefault();
  const url = repoInput.value.trim();
  if (!url || isStreaming) return;

  repoUrl = url;
  summary = null;
  filesList = [];
  closeCodeViewer();
  fileSearchInput.value = '';
  
  if (pollingInterval) {
    clearInterval(pollingInterval);
  }

  // Reset Progress display
  progressContainer.classList.remove('hidden');
  progressStatus.innerHTML = `<span class="pulse-dot"></span> Initiating...`;
  progressPct.textContent = '5%';
  progressBar.style.width = '5%';
  progressFiles.textContent = '';
  progressError.classList.add('hidden');
  progressBar.classList.remove('bg-red-500');
  
  repoSummaryPanel.classList.add('hidden');
  fileExplorerPanel.classList.add('hidden');

  try {
    indexSubmitBtn.disabled = true;
    indexSubmitBtn.classList.add('opacity-50');

    const res = await fetchAPI('/index', {
      method: 'POST',
      body: JSON.stringify({ repo_url: url })
    });

    pollIndexStatus(res.task_id);

  } catch (err) {
    showIndexError(err.message || "Failed to trigger indexing");
  }
}

function pollIndexStatus(taskId) {
  pollingInterval = setInterval(async () => {
    try {
      const statusRes = await fetchAPI(`/index/status/${taskId}`);
      
      progressStatus.innerHTML = `<span class="pulse-dot"></span> ${statusRes.status}`;
      progressPct.textContent = `${statusRes.progress}%`;
      progressBar.style.width = `${statusRes.progress}%`;
      
      if (statusRes.total_files > 0) {
        progressFiles.textContent = `Processed ${statusRes.processed_files}/${statusRes.total_files} files`;
      }

      if (statusRes.status === 'completed') {
        clearInterval(pollingInterval);
        pollingInterval = null;
        indexSubmitBtn.disabled = false;
        indexSubmitBtn.classList.remove('opacity-50');

        confetti({
          particleCount: 80,
          spread: 60,
          origin: { y: 0.8 },
          colors: ['#6366F1', '#06B6D4', '#10B981']
        });

        loadRepositoryMetadata();
      } else if (statusRes.status === 'failed') {
        clearInterval(pollingInterval);
        pollingInterval = null;
        showIndexError(statusRes.error || "Indexing failed");
      }

    } catch (err) {
      clearInterval(pollingInterval);
      pollingInterval = null;
      showIndexError(err.message || "Connection lost during status check");
    }
  }, 1200);
}

function showIndexError(msg) {
  indexSubmitBtn.disabled = false;
  indexSubmitBtn.classList.remove('opacity-50');
  progressStatus.innerHTML = `Failed`;
  progressError.textContent = `Error: ${msg}`;
  progressError.classList.remove('hidden');
  progressBar.classList.add('bg-red-500');
  progressBar.style.width = '100%';
}

async function loadRepositoryMetadata() {
  try {
    const [sumRes, filesRes] = await Promise.all([
      fetchAPI(`/summary?repo_url=${encodeURIComponent(repoUrl)}`),
      fetchAPI(`/files?repo_url=${encodeURIComponent(repoUrl)}`)
    ]);

    summary = sumRes;
    filesList = filesRes;

    renderRepositorySummary();
    renderFileTree();
    
    repoSummaryPanel.classList.remove('hidden');
    fileExplorerPanel.classList.remove('hidden');
    
    contextBadge.textContent = `Context: ${repoUrl.replace("https://github.com/", "")}`;
    contextBadge.classList.remove('hidden');

  } catch (err) {
    console.error("Failed to load repo metadata:", err);
  }
}

function renderRepositorySummary() {
  summaryTitle.textContent = `${summary.repo_name}`;
  summaryDesc.textContent = summary.description;
  summaryFilesCount.textContent = summary.num_files;
  summaryClassesCount.textContent = summary.classes_count || 0;
  summaryFuncsCount.textContent = summary.functions_count || 0;

  frameworkList.innerHTML = '';
  if (summary.frameworks && summary.frameworks.length > 0) {
    summary.frameworks.forEach(fw => {
      const badge = document.createElement('span');
      badge.className = 'bg-indigo-950/60 text-indigo-300 border border-indigo-800/40 rounded px-1.5 py-0.5 text-[9px] font-mono flex items-center gap-1';
      badge.innerHTML = `<i data-lucide="cpu" class="w-2.5 h-2.5"></i> ${fw}`;
      frameworkList.appendChild(badge);
    });
  }

  languagesBar.innerHTML = '';
  languagesLegend.innerHTML = '';
  
  const colors = ['bg-amber-500', 'bg-blue-400', 'bg-emerald-400', 'bg-red-500', 'bg-purple-400'];
  const dotColors = ['bg-amber-500', 'bg-blue-400', 'bg-emerald-400', 'bg-red-500'];

  const entries = Object.entries(summary.languages);
  entries.slice(0, 5).forEach(([lang, pct], idx) => {
    const barSegment = document.createElement('div');
    barSegment.className = `${colors[idx % colors.length]} h-full`;
    barSegment.style.width = `${pct}%`;
    barSegment.title = `${lang}: ${pct}%`;
    languagesBar.appendChild(barSegment);
  });

  entries.slice(0, 4).forEach(([lang, pct], idx) => {
    const legendItem = document.createElement('span');
    legendItem.className = 'flex items-center gap-1';
    legendItem.innerHTML = `<span class="w-1.5 h-1.5 rounded-full ${dotColors[idx % dotColors.length]}"></span> ${lang} (${pct}%)`;
    languagesLegend.appendChild(legendItem);
  });

  lucide.createIcons();
}

// ============================================
// FILE TREE EXPLORER
// ============================================

function handleFileSearch() {
  renderFileTree();
}

function buildFileTreeModel(files) {
  const root = { name: 'root', type: 'directory', path: '', children: [] };
  files.forEach(file => {
    const parts = file.path.split('/');
    let current = root;
    parts.forEach((part, index) => {
      const isLast = index === parts.length - 1;
      const currentPath = parts.slice(0, index + 1).join('/');
      let child = current.children.find(c => c.name === part);
      if (!child) {
        if (isLast) {
          child = { name: part, type: 'file', path: file.path, size: file.size, language: file.language };
        } else {
          child = { name: part, type: 'directory', path: currentPath, children: [] };
        }
        current.children.push(child);
      }
      current = child;
    });
  });
  const sortNode = (node) => {
    if (node.children) {
      node.children.sort((a, b) => {
        if (a.type !== b.type) return a.type === 'directory' ? -1 : 1;
        return a.name.localeCompare(b.name);
      });
      node.children.forEach(sortNode);
    }
  };
  sortNode(root);
  return root;
}

function renderFileTree() {
  treeContainer.innerHTML = '';
  if (filesList.length === 0) return;

  const searchQuery = fileSearchInput.value.toLowerCase().trim();
  let list = filesList;
  if (searchQuery) {
    list = filesList.filter(f => f.path.toLowerCase().includes(searchQuery));
  }

  const treeModel = buildFileTreeModel(list);
  const generateHTML = (node, depth) => {
    const container = document.createElement('div');
    node.children.forEach(child => {
      const isDir = child.type === 'directory';
      const nodeEl = document.createElement('div');
      const paddingLeft = depth * 12 + 8;
      nodeEl.style.paddingLeft = `${paddingLeft}px`;
      
      const isSelected = selectedFile === child.path;
      nodeEl.className = `flex items-center gap-2 py-1 px-2 rounded cursor-pointer transition-colors text-slate-400 hover:bg-brand-darkBorder/30 hover:text-slate-200 ${
        isSelected ? 'bg-brand-accent/20 text-white font-medium border-l-2 border-brand-accent' : ''
      }`;
      
      let icon = '<i data-lucide="file-code" class="w-3.5 h-3.5 text-slate-500"></i>';
      if (isDir) {
        icon = '<i data-lucide="folder" class="w-3.5 h-3.5 text-indigo-400"></i>';
      } else {
        const lang = child.language?.toLowerCase() || '';
        const langColors = {
          python: 'text-amber-500',
          javascript: 'text-yellow-400',
          typescript: 'text-blue-400',
          java: 'text-red-500',
          cpp: 'text-pink-400',
          c_sharp: 'text-purple-400',
          go: 'text-cyan-400',
          rust: 'text-orange-500'
        };
        icon = `<i data-lucide="file-code" class="w-3.5 h-3.5 ${langColors[lang] || 'text-slate-400'}"></i>`;
      }

      nodeEl.innerHTML = `
        ${icon}
        <span class="truncate select-none">${child.name}</span>
        ${!isDir && child.size ? `<span class="ml-auto text-[9px] text-slate-500 font-mono">${Math.round(child.size / 1024)} KB</span>` : ''}
      `;
      container.appendChild(nodeEl);

      if (isDir) {
        const childContainer = document.createElement('div');
        childContainer.className = searchQuery ? '' : 'hidden';
        nodeEl.addEventListener('click', (e) => {
          e.stopPropagation();
          const folderIcon = nodeEl.querySelector('[data-lucide]');
          const collapsed = childContainer.classList.toggle('hidden');
          folderIcon.setAttribute('data-lucide', collapsed ? 'folder' : 'folder-open');
          lucide.createIcons();
        });
        childContainer.appendChild(generateHTML(child, depth + 1));
        container.appendChild(childContainer);
      } else {
        nodeEl.addEventListener('click', (e) => {
          e.stopPropagation();
          selectFileItem(child.path);
        });
      }
    });
    return container;
  };

  treeContainer.appendChild(generateHTML(treeModel, 0));
  lucide.createIcons();
}

// ============================================
// CODE VIEWER
// ============================================

async function selectFileItem(path, highlightRange = null) {
  selectedFile = path;
  renderFileTree();
  codeViewerEmpty.classList.add('hidden');
  codeViewerActive.classList.remove('hidden');
  fileLoadingOverlay.classList.remove('hidden');

  try {
    const fileRes = await fetchAPI(`/file/${encodeURIComponent(path)}?repo_url=${encodeURIComponent(repoUrl)}`);
    codeViewerFilename.textContent = path.split('/').pop();
    codeViewerFilepath.textContent = path;
    renderCode(fileRes.content, fileRes.language, highlightRange);
  } catch (err) {
    codeBox.innerHTML = `<span class="text-red-400 p-4 block">Error loading file: ${err.message}</span>`;
  } finally {
    fileLoadingOverlay.classList.add('hidden');
  }
}

function renderCode(content, language, highlightRange) {
  const lines = content.split('\n');
  codeBox.innerHTML = '';
  codeBox.className = `language-${language} line-numbers`;
  
  lines.forEach((line, index) => {
    const lineNum = index + 1;
    const lineSpan = document.createElement('span');
    lineSpan.className = 'line-span flex select-text';
    lineSpan.id = `line-${lineNum}`;
    
    const gutter = document.createElement('span');
    gutter.className = 'w-10 text-right text-slate-600 font-mono select-none pr-3 shrink-0 border-r border-brand-darkBorder/40 mr-3';
    gutter.textContent = lineNum;
    
    const codeText = document.createElement('span');
    codeText.className = 'font-mono text-slate-300 whitespace-pre';
    codeText.textContent = line || ' ';
    
    lineSpan.appendChild(gutter);
    lineSpan.appendChild(codeText);
    
    if (highlightRange && lineNum >= highlightRange.start && lineNum <= highlightRange.end) {
      lineSpan.classList.add('line-highlight');
    }
    codeBox.appendChild(lineSpan);
  });

  Prism.highlightElement(codeBox);

  if (highlightRange && highlightRange.start) {
    setTimeout(() => {
      const firstLine = document.getElementById(`line-${highlightRange.start}`);
      if (firstLine) firstLine.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 250);
  }
}

function closeCodeViewer() {
  selectedFile = null;
  codeViewerActive.classList.add('hidden');
  codeViewerEmpty.classList.remove('hidden');
  renderFileTree();
}

function copyCodeToClipboard() {
  if (!codeBox.textContent) return;
  const text = Array.from(codeBox.querySelectorAll('.line-span'))
    .map(span => span.querySelector('span:nth-child(2)').textContent)
    .join('\n');

  navigator.clipboard.writeText(text).then(() => {
    const copyIcon = codeViewerCopyBtn.querySelector('[data-lucide]');
    copyIcon.setAttribute('data-lucide', 'check');
    copyIcon.classList.add('text-brand-emerald');
    lucide.createIcons();
    
    setTimeout(() => {
      copyIcon.setAttribute('data-lucide', 'copy');
      copyIcon.classList.remove('text-brand-emerald');
      lucide.createIcons();
    }, 2000);
  });
}

// ============================================
// CHAT & STREAMING REST CALLBACKS
// ============================================

function renderConversations() {
  chatListContainer.innerHTML = '';
  conversations.forEach(c => {
    const activeClass = activeConversationId === c.id ? 'bg-indigo-950/45 text-indigo-300 border-l border-brand-accent' : 'text-slate-400 hover:bg-brand-darkBorder/20 hover:text-slate-200';
    const wrapper = document.createElement('div');
    wrapper.className = `group flex items-center justify-between text-xs py-1.5 px-2 rounded cursor-pointer transition-colors ${activeClass}`;
    wrapper.innerHTML = `
      <span class="chat-item-text truncate max-w-[190px]">${c.title}</span>
      <button class="delete-chat-btn opacity-0 group-hover:opacity-100 text-slate-500 hover:text-red-400 p-0.5 rounded transition-all">
        <i data-lucide="trash-2" class="w-3 h-3"></i>
      </button>
    `;
    
    wrapper.addEventListener('click', () => selectConversation(c.id));
    wrapper.querySelector('.delete-chat-btn').addEventListener('click', (e) => {
      e.stopPropagation();
      handleDeleteConversation(c.id);
    });
    chatListContainer.appendChild(wrapper);
  });
  lucide.createIcons();
}

function selectConversation(id) {
  activeConversationId = id;
  renderConversations();
  renderChatMessages();
}

function handleCreateConversation() {
  const newId = `conv_${Date.now()}`;
  conversations.unshift({ id: newId, title: 'New Conversation' });
  conversationMessages[newId] = [];
  selectConversation(newId);
}

function handleDeleteConversation(id) {
  if (conversations.length === 1) handleCreateConversation();
  conversations = conversations.filter(c => c.id !== id);
  delete conversationMessages[id];
  if (activeConversationId === id) activeConversationId = conversations[0].id;
  selectConversation(activeConversationId);
}

function renderChatMessages() {
  chatMessagesContainer.innerHTML = '';
  const messages = conversationMessages[activeConversationId] || [];

  if (messages.length === 0) {
    chatSplash.classList.remove('hidden');
    activeSuggestions.classList.add('hidden');
    return;
  }

  chatSplash.classList.add('hidden');
  activeSuggestions.classList.remove('hidden');

  messages.forEach(m => {
    appendChatBubbleUI(m.role, m.content, m.citations);
  });
  scrollChatBottom();
}

function appendChatBubbleUI(role, markdownContent, citations) {
  const isUser = role === 'user';
  const bubbleWrapper = document.createElement('div');
  bubbleWrapper.className = `message-bubble-row ${isUser ? 'ml-auto justify-end' : 'mr-auto'}`;

  const avatar = isUser 
    ? `<div class="message-avatar user-avatar-style">
         <i data-lucide="user" class="text-brand-accent w-4 h-4"></i>
       </div>`
    : `<div class="message-avatar bot-avatar-style">
         <i data-lucide="bot" class="text-indigo-400 w-4 h-4"></i>
       </div>`;

  const metaHeader = isUser ? 'Developer' : 'RAG Assistant';
  const headerIcon = isUser ? 'user' : 'bot';
  const htmlBody = marked.parse(markdownContent);

  const bubbleContent = document.createElement('div');
  bubbleContent.className = 'message-bubble-content';
  bubbleContent.innerHTML = `
    <div class="message-card ${isUser ? 'user-card-style' : 'bot-card-style'}">
      <div class="bubble-meta-header">
        <i data-lucide="${headerIcon}" class="w-2.5 h-2.5"></i>
        ${metaHeader}
      </div>
      <div class="markdown-body text-sm leading-relaxed">${htmlBody}</div>
    </div>
  `;

  // Intercept Markdown Links
  const markdownContainer = bubbleContent.querySelector('.markdown-body');
  markdownContainer.querySelectorAll('a').forEach(link => {
    const href = link.getAttribute('href');
    if (href && (href.startsWith('file://') || href.startsWith('file:///'))) {
      const cleanPath = href.replace(/^file:\/\/\/?/, '');
      const hashMatch = cleanPath.match(/#L(\d+)(?:-L(\d+))?$/);
      let lineStart = null, lineEnd = null, path = cleanPath;
      if (hashMatch) {
        lineStart = parseInt(hashMatch[1], 10);
        lineEnd = hashMatch[2] ? parseInt(hashMatch[2], 10) : lineStart;
        path = cleanPath.split('#')[0];
      }
      link.className = 'text-brand-cyan hover:underline font-mono text-[13px] bg-brand-cyan/10 hover:bg-brand-cyan/15 rounded px-1.5 py-0.5 border border-brand-cyan/20 inline-flex items-center gap-1 transition-all align-middle cursor-pointer';
      link.innerHTML = `<span class="w-1 h-1 rounded-full bg-brand-cyan"></span> ${link.textContent}`;
      link.addEventListener('click', (e) => {
        e.preventDefault();
        selectFileItem(path, { start: lineStart, end: lineEnd });
      });
    } else {
      link.className = 'text-brand-accent hover:underline font-medium';
      link.setAttribute('target', '_blank');
      link.setAttribute('rel', 'noopener noreferrer');
    }
  });

  // Citations list
  if (!isUser && citations && citations.length > 0) {
    const citationsList = document.createElement('div');
    citationsList.className = 'flex flex-col gap-1.5 pl-2';
    let chipsHTML = '';
    citations.forEach(c => {
      chipsHTML += `
        <div class="citation-chip bg-brand-darkLighter border border-brand-darkBorder/85 hover:border-brand-accent/65 text-slate-400 hover:text-white px-2.5 py-1.5 rounded-lg text-xs cursor-pointer flex items-center gap-2 select-none transition-all duration-150"
             data-path="${c.path}" data-start="${c.line_start}" data-end="${c.line_end}">
          <span class="w-1.5 h-1.5 rounded-full bg-brand-cyan shrink-0"></span>
          <div class="flex flex-col text-left">
            <span class="font-semibold text-slate-300 text-[11px] truncate max-w-[130px]">${c.filename}</span>
            <span class="text-[9px] text-slate-500 font-mono truncate max-w-[150px]">L${c.line_start}-${c.line_end}</span>
          </div>
        </div>
      `;
    });
    citationsList.innerHTML = `
      <span class="text-[10px] text-slate-500 font-mono uppercase flex items-center gap-1 select-none">
        <i data-lucide="terminal" class="w-2.5 h-2.5"></i> Retrieved Code Citations:
      </span>
      <div class="flex flex-wrap gap-2">${chipsHTML}</div>
    `;
    citationsList.querySelectorAll('.citation-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        const p = chip.getAttribute('data-path');
        const s = parseInt(chip.getAttribute('data-start'), 10);
        const e = parseInt(chip.getAttribute('data-end'), 10);
        selectFileItem(p, { start: s, end: e });
      });
    });
    bubbleContent.appendChild(citationsList);
  }

  if (isUser) {
    bubbleWrapper.appendChild(bubbleContent);
    bubbleWrapper.appendChild(avatar);
  } else {
    bubbleWrapper.appendChild(avatar);
    bubbleWrapper.appendChild(bubbleContent);
  }
  chatMessagesContainer.appendChild(bubbleWrapper);
  lucide.createIcons();
  return bubbleWrapper;
}

async function handleChatSubmit(e) {
  e.preventDefault();
  const query = chatInput.value.trim();
  if (!query || isStreaming) return;
  
  if (!repoUrl) {
    alert("Please load and index a codebase repository in the sidebar first!");
    return;
  }

  const currentSessionId = activeConversationId;
  const history = conversationMessages[currentSessionId];
  
  // Add user query to state
  history.push({ role: 'user', content: query });
  chatInput.value = '';
  
  const conv = conversations.find(c => c.id === currentSessionId);
  if (conv && conv.title === 'New Conversation') {
    conv.title = query.length > 25 ? query.substring(0, 22) + '...' : query;
    renderConversations();
  }

  renderChatMessages();

  isStreaming = true;
  chatSubmitBtn.disabled = true;
  chatSubmitBtn.classList.add('opacity-50');

  // Load loading dot typing indicator
  const streamBubble = document.createElement('div');
  streamBubble.className = 'message-bubble-row mr-auto';
  streamBubble.innerHTML = `
    <div class="message-avatar bot-avatar-style animate-pulse">
      <i data-lucide="bot" class="text-indigo-400 w-4 h-4"></i>
    </div>
    <div class="message-card bot-card-style flex items-center justify-center min-w-[70px]">
      <div class="dot-typing"></div>
    </div>
  `;
  chatMessagesContainer.appendChild(streamBubble);
  lucide.createIcons();
  scrollChatBottom();

  try {
    const data = await fetchAPI('/chat', {
      method: 'POST',
      body: JSON.stringify({
        query: query,
        conversation_id: currentSessionId,
        repo_url: repoUrl
      })
    });

    chatMessagesContainer.removeChild(streamBubble);

    history.push({
      role: 'assistant',
      content: data.answer,
      citations: data.citations
    });

    renderChatMessages();

  } catch (err) {
    if (chatMessagesContainer.contains(streamBubble)) {
      chatMessagesContainer.removeChild(streamBubble);
    }
    appendChatBubbleUI('assistant', `Failed to retrieve answer: ${err.message}`, []);
  } finally {
    isStreaming = false;
    chatSubmitBtn.disabled = false;
    chatSubmitBtn.classList.remove('opacity-50');
  }
}

// ============================================
// HELPERS
// ============================================

async function fetchAPI(endpoint, options = {}) {
  const url = `/api${endpoint}`;
  const headers = { 'Content-Type': 'application/json', ...options.headers };
  const res = await fetch(url, { ...options, headers });
  
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Backend request failed");
  }
  return res.json();
}

function scrollChatBottom() {
  chatMessagesContainer.scrollTop = chatMessagesContainer.scrollHeight;
}
