document.addEventListener('DOMContentLoaded', () => {
    // State
    let chatMessages = [];
    let presentationData = null;
    let currentSlideIndex = 0;

    // DOM Elements
    const views = {
        interview: document.getElementById('interview-view'),
        presentation: document.getElementById('presentation-view')
    };
    
    const navLinks = document.querySelectorAll('.nav-links li');
    const navPresentation = document.getElementById('nav-presentation');
    
    const chatContainer = document.getElementById('chat-messages');
    const chatInput = document.getElementById('chat-input');
    const sendBtn = document.getElementById('send-btn');
    
    const loadingOverlay = document.getElementById('loading-overlay');
    const loadingText = document.getElementById('loading-text');
    
    const slidesList = document.getElementById('slides-list');
    const slidePreview = document.getElementById('slide-preview');
    const presentationMeta = document.getElementById('presentation-meta');
    
    const reviseInput = document.getElementById('revise-input');
    const reviseBtn = document.getElementById('revise-btn');
    const downloadBtn = document.getElementById('download-btn');
    
    const toastEl = document.getElementById('toast');
    const toastMsg = document.getElementById('toast-message');

    // Utility: Show Toast Notification
    function showToast(message, duration = 3000) {
        toastMsg.textContent = message;
        toastEl.classList.remove('hidden');
        setTimeout(() => toastEl.classList.add('hidden'), duration);
    }

    // Utility: Show/Hide Loading
    function setLoading(isLoading, text = "Memproses...") {
        loadingText.textContent = text;
        if (isLoading) {
            loadingOverlay.classList.remove('hidden');
        } else {
            loadingOverlay.classList.add('hidden');
        }
    }

    // Utility: Switch Views
    function switchView(viewName) {
        Object.values(views).forEach(v => v.classList.remove('active'));
        views[viewName].classList.add('active');
        
        navLinks.forEach(link => {
            if (link.dataset.target === `${viewName}-view`) {
                link.classList.add('active');
            } else {
                link.classList.remove('active');
            }
        });
    }

    // Navigation Click Handlers
    navLinks.forEach(link => {
        link.addEventListener('click', () => {
            if (link.classList.contains('disabled')) return;
            const target = link.dataset.target.replace('-view', '');
            switchView(target);
        });
    });

    // Chat UI Functions
    function appendMessage(role, content) {
        const msgDiv = document.createElement('div');
        msgDiv.className = `message ${role}`;
        
        const bubble = document.createElement('div');
        bubble.className = 'message-bubble';
        
        // Convert some basic markdown to HTML for assistant replies
        let htmlContent = content;
        if (role === 'assistant') {
            htmlContent = htmlContent
                .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                .replace(/\n/g, '<br>');
        }
        
        bubble.innerHTML = htmlContent;
        msgDiv.appendChild(bubble);
        chatContainer.appendChild(msgDiv);
        
        // Scroll to bottom
        chatContainer.scrollTop = chatContainer.scrollHeight;
    }

    // API Initialization
    async function initChat() {
        try {
            // Get system prompt
            const sysRes = await fetch('/api/system_prompt');
            const sysData = await sysRes.json();
            chatMessages.push({ role: "system", content: sysData.prompt });

            // Get initial greeting
            const greetRes = await fetch('/api/greeting');
            const greetData = await greetRes.json();
            
            chatMessages.push({ role: "assistant", content: greetData.greeting });
            appendMessage('assistant', greetData.greeting);
        } catch (error) {
            console.error("Init Error:", error);
            showToast("Gagal terhubung ke server.");
        }
    }

    // Handle Sending Chat Message
    async function sendChatMessage() {
        const text = chatInput.value.trim();
        if (!text) return;

        chatInput.value = '';
        appendMessage('user', text);
        chatMessages.push({ role: "user", content: text });
        
        setLoading(true, "Asisten sedang membalas...");

        try {
            const res = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ messages: chatMessages })
            });
            
            if (!res.ok) throw new Error("Gagal mengirim pesan");
            
            const data = await res.json();
            let replyText = data.reply;
            
            const isDone = replyText.includes("[DONE]");
            if (isDone) {
                replyText = replyText.replace("[DONE]", "").trim();
            }

            if (replyText) {
                chatMessages.push({ role: "assistant", content: replyText });
                appendMessage('assistant', replyText);
            }

            if (isDone) {
                appendMessage('assistant', "✅ Informasi sudah cukup! Sedang merangkum dan membuat presentasi...");
                await generatePresentationFlow();
            }

        } catch (error) {
            console.error(error);
            showToast("Error: " + error.message);
        } finally {
            setLoading(false);
        }
    }

    chatInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') sendChatMessage();
    });
    sendBtn.addEventListener('click', sendChatMessage);

    // Presentation Generation Flow
    async function generatePresentationFlow() {
        try {
            // 1. Extract Context
            setLoading(true, "Mengekstrak data proyek...");
            const ctxRes = await fetch('/api/extract_context', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ messages: chatMessages })
            });
            const ctxData = await ctxRes.json();
            const context = ctxData.context;

            // 2. Generate Presentation
            setLoading(true, "Menyusun struktur slide & konten...");
            const genRes = await fetch('/api/generate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ context: context })
            });
            const genData = await genRes.json();
            
            presentationData = genData.presentation;
            renderPresentation();
            
            // Enable and switch to presentation view
            navPresentation.classList.remove('disabled');
            switchView('presentation');
            showToast("Presentasi berhasil dibuat! 🎉");

        } catch (error) {
            console.error(error);
            showToast("Gagal membuat presentasi.");
        } finally {
            setLoading(false);
        }
    }

    // Render Presentation Data
    function renderPresentation() {
        if (!presentationData) return;
        
        const slides = presentationData.slides || [];
        const meta = presentationData.metadata || {};
        
        presentationMeta.textContent = `Total Slides: ${meta.total_slides || slides.length} | Duration: ~${meta.estimated_duration_minutes || 0} mins`;
        
        // Render List
        slidesList.innerHTML = '';
        slides.forEach((slide, index) => {
            const item = document.createElement('div');
            item.className = `slide-item ${index === currentSlideIndex ? 'active' : ''}`;
            
            item.innerHTML = `
                <div class="slide-item-header">
                    <span>Slide ${slide.slide_number}</span>
                    <span>${slide.type}</span>
                </div>
                <div class="slide-item-title">${slide.title}</div>
            `;
            
            item.addEventListener('click', () => {
                currentSlideIndex = index;
                renderPresentation(); // Re-render to update active state & preview
            });
            
            slidesList.appendChild(item);
        });

        // Render Preview
        if (slides.length > 0) {
            const activeSlide = slides[currentSlideIndex];
            
            let bulletsHtml = '';
            if (activeSlide.bullets && activeSlide.bullets.length > 0) {
                bulletsHtml = `<ul>${activeSlide.bullets.map(b => `<li>${b}</li>`).join('')}</ul>`;
            }
            
            slidePreview.innerHTML = `
                <div class="slide-meta-badge">${activeSlide.type}</div>
                <h2>${activeSlide.title}</h2>
                ${bulletsHtml}
                
                ${activeSlide.speaker_notes ? `
                    <div class="speaker-notes">
                        <h4>Speaker Notes</h4>
                        <p>${activeSlide.speaker_notes}</p>
                    </div>
                ` : ''}
                
                ${activeSlide.visual_suggestion && activeSlide.visual_suggestion !== 'none' ? `
                    <div style="margin-top: 2rem; padding: 1rem; border: 1px dashed #cbd5e1; border-radius: 8px; text-align: center; color: #64748b;">
                        <i class="fa-solid fa-image"></i> Visual Suggestion: <strong>${activeSlide.visual_suggestion}</strong>
                    </div>
                ` : ''}
            `;
        }
    }

    // Revision Flow
    async function revisePresentation() {
        const instruction = reviseInput.value.trim();
        if (!instruction || !presentationData) return;

        reviseInput.value = '';
        setLoading(true, "Merevisi presentasi...");

        try {
            const res = await fetch('/api/revise', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    presentation: presentationData,
                    instruction: instruction
                })
            });
            
            if (!res.ok) throw new Error("Gagal merevisi");
            
            const data = await res.json();
            presentationData = data.presentation;
            
            // Adjust currentSlideIndex if out of bounds
            if (currentSlideIndex >= presentationData.slides.length) {
                currentSlideIndex = Math.max(0, presentationData.slides.length - 1);
            }
            
            renderPresentation();
            showToast("Revisi berhasil diaplikasikan!");

        } catch (error) {
            console.error(error);
            showToast("Gagal merevisi presentasi.");
        } finally {
            setLoading(false);
        }
    }

    reviseInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') revisePresentation();
    });
    reviseBtn.addEventListener('click', revisePresentation);

    // Download JSON
    downloadBtn.addEventListener('click', () => {
        if (!presentationData) return;
        
        const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(presentationData, null, 2));
        const anchor = document.createElement('a');
        anchor.setAttribute("href", dataStr);
        anchor.setAttribute("download", "presentation_output.json");
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        showToast("File berhasil diunduh.");
    });

    // Start
    initChat();
});
