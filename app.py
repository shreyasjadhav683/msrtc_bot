from flask import Flask, render_template_string, request, jsonify, redirect, url_for
import json
import threading
import msrtc_bot
import os

app = Flask(__name__)

# Global reference to track the bot thread
bot_thread = None

# Basic HTML template using Tailwind CSS for premium aesthetic
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MSRTC Bot Dashboard</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        body {
            font-family: 'Outfit', sans-serif;
            background-color: #0f172a;
            /* Scenic background with overlay */
            background-image: linear-gradient(rgba(15, 23, 42, 0.8), rgba(15, 23, 42, 0.95)), url('https://images.unsplash.com/photo-1544620347-c4fd4a3d5957?q=80&w=2069&auto=format&fit=crop');
            background-size: cover;
            background-position: center;
            background-attachment: fixed;
            color: #f8fafc;
            min-height: 100vh;
        }
        
        .glass-panel {
            background: rgba(30, 41, 59, 0.4);
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            border: 1px solid rgba(255, 255, 255, 0.08);
            box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(255, 255, 255, 0.05) inset;
        }
        
        .input-glass {
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid rgba(255, 255, 255, 0.1);
            color: white;
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        }
        
        .input-glass:focus {
            outline: none;
            border-color: #38bdf8;
            box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.2);
            background: rgba(15, 23, 42, 0.8);
            transform: translateY(-1px);
        }

        /* Custom Toggle Switch */
        .toggle-checkbox:checked {
            right: 0;
            border-color: #38bdf8;
        }
        .toggle-checkbox:checked + .toggle-label {
            background-color: #38bdf8;
        }

        .btn-gradient {
            background: linear-gradient(135deg, #38bdf8 0%, #3b82f6 100%);
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
            position: relative;
            overflow: hidden;
        }
        
        .btn-gradient::after {
            content: '';
            position: absolute;
            top: 0; left: -100%; width: 50%; height: 100%;
            background: linear-gradient(to right, rgba(255,255,255,0) 0%, rgba(255,255,255,0.2) 50%, rgba(255,255,255,0) 100%);
            transform: skewX(-20deg);
            transition: all 0.5s ease;
        }
        
        .btn-gradient:hover {
            transform: translateY(-2px) scale(1.01);
            box-shadow: 0 15px 30px -10px rgba(56, 189, 248, 0.6);
        }
        
        .btn-gradient:hover::after {
            left: 200%;
        }
        
        .animate-float {
            animation: float 6s ease-in-out infinite;
        }
        
        @keyframes float {
            0% { transform: translateY(0px); }
            50% { transform: translateY(-10px); }
            100% { transform: translateY(0px); }
        }
    </style>
</head>
<body class="p-4 sm:p-8 min-h-screen">

    <div class="max-w-md mx-auto mt-12 mb-12">
        <div class="glass-panel w-full rounded-3xl p-8 relative overflow-hidden animate-float" style="animation-duration: 8s;">
        
        <!-- Glowing Orbs behind the panel -->
        <div class="absolute -top-32 -right-32 w-64 h-64 bg-sky-500 rounded-full mix-blend-screen filter blur-[80px] opacity-20 pointer-events-none"></div>
        <div class="absolute -bottom-32 -left-32 w-64 h-64 bg-indigo-500 rounded-full mix-blend-screen filter blur-[80px] opacity-20 pointer-events-none"></div>

        <div class="relative z-10">
            <div class="flex items-center justify-center mb-6">
                <div class="w-12 h-12 rounded-2xl bg-gradient-to-br from-sky-400 to-blue-600 flex items-center justify-center shadow-lg shadow-blue-500/30 mr-4">
                    <svg class="w-6 h-6 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4"></path></svg>
                </div>
                <div>
                    <h1 class="text-3xl font-bold tracking-tight text-white">AutoBot</h1>
                    <p class="text-sky-300 text-xs font-medium uppercase tracking-wider">MSRTC Tracker Daemon</p>
                </div>
            </div>

            {% if status_msg %}
            <div class="mb-6 p-4 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-sm flex items-center shadow-inner">
                <div class="p-1 rounded-full bg-emerald-500/20 mr-3">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M5 13l4 4L19 7"></path></svg>
                </div>
                {{ status_msg }}
            </div>
            {% endif %}

            <form action="/update" method="POST" class="space-y-5">
                
                <div class="space-y-1.5">
                    <label class="block text-xs font-semibold text-slate-400 uppercase tracking-wider ml-1">Target Date</label>
                    <div class="relative">
                        <div class="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none">
                            <svg class="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"></path></svg>
                        </div>
                        <input type="text" name="target_date" value="{{ config.target_date }}" required
                            class="input-glass w-full rounded-2xl pl-12 pr-4 py-3.5 text-sm font-medium" placeholder="DD/MM/YYYY">
                    </div>
                </div>

                <div class="space-y-1.5">
                    <label class="block text-xs font-semibold text-slate-400 uppercase tracking-wider ml-1">Alert Email</label>
                    <div class="relative">
                        <div class="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none">
                            <svg class="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"></path></svg>
                        </div>
                        <input type="email" name="receiver_email" value="{{ config.receiver_email }}" required
                            class="input-glass w-full rounded-2xl pl-12 pr-4 py-3.5 text-sm font-medium" placeholder="your@email.com">
                    </div>
                </div>

                <div class="flex items-center justify-between p-4 mt-2 rounded-2xl input-glass border-transparent">
                    <div class="flex items-center">
                        <div class="p-2 rounded-xl bg-slate-800/50 mr-3">
                            <svg class="w-5 h-5 text-sky-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 20l-5.447-2.724A1 1 0 013 16.382V5.618a1 1 0 011.447-.894L9 7m0 13l6-3m-6 3V7m6 10l4.553 2.276A1 1 0 0021 18.382V7.618a1 1 0 00-.553-.894L15 4m0 13V4m0 0L9 7"></path></svg>
                        </div>
                        <div>
                            <h3 class="text-sm font-semibold text-slate-200">Direction</h3>
                            <p class="text-[11px] font-medium mt-0.5 tracking-wide" id="dir-text">
                                {% if config.swap_locations %}
                                    <span class="text-sky-300">DAPOLI ➔ MUMBAI</span>
                                {% else %}
                                    <span class="text-blue-300">MUMBAI ➔ DAPOLI</span>
                                {% endif %}
                            </p>
                        </div>
                    </div>
                    
                    <div class="relative inline-block w-12 mr-1 align-middle select-none">
                        <input type="checkbox" name="swap_locations" id="toggle" class="toggle-checkbox absolute block w-6 h-6 rounded-full bg-white border-4 border-slate-700 appearance-none cursor-pointer z-10 transition-transform duration-300 ease-in-out" {% if config.swap_locations %}checked{% endif %}/>
                        <label for="toggle" class="toggle-label block overflow-hidden h-6 rounded-full bg-slate-700 cursor-pointer transition-colors duration-300"></label>
                    </div>
                </div>

                <button type="submit" 
                        class="btn-gradient w-full py-4 rounded-2xl font-bold text-white tracking-wide mt-6 shadow-xl flex justify-center items-center {% if is_running %}opacity-50 cursor-not-allowed{% endif %}"
                        {% if is_running %}disabled{% endif %}>
                    {% if is_running %}Bot is Actively Searching...{% else %}Deploy Configuration{% endif %}
                    {% if not is_running %}
                    <svg class="w-4 h-4 ml-2" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M14 5l7 7m0 0l-7 7m7-7H3"></path></svg>
                    {% endif %}
                </button>
            </form>
            
            {% if is_running %}
            <form action="/stop" method="POST" class="mt-4">
                <button type="submit" class="w-full py-3 rounded-2xl font-semibold text-rose-400 bg-rose-500/10 border border-rose-500/20 tracking-wide flex justify-center items-center hover:bg-rose-500/20 transition-colors">
                    Stop Bot
                    <svg class="w-4 h-4 ml-2" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 10a1 1 0 011-1h4a1 1 0 011 1v4a1 1 0 01-1 1h-4a1 1 0 01-1-1v-4z"></path></svg>
                </button>
            </form>
            {% endif %}
            
            <div class="mt-8 pt-6 border-t border-slate-700/50 flex justify-center flex-col items-center">
                {% if is_running %}
                <div class="inline-flex items-center px-4 py-1.5 rounded-full bg-sky-500/10 border border-sky-500/20 text-sky-400 text-xs font-semibold tracking-wide mb-3">
                    <span class="relative flex h-2 w-2 mr-2.5">
                      <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-sky-400 opacity-75"></span>
                      <span class="relative inline-flex rounded-full h-2 w-2 bg-sky-500"></span>
                    </span>
                    Daemon Active
                </div>
                {% else %}
                <div class="inline-flex items-center px-4 py-1.5 rounded-full bg-slate-500/10 border border-slate-500/20 text-slate-400 text-xs font-semibold tracking-wide mb-3">
                    <span class="relative flex h-2 w-2 mr-2.5">
                      <span class="relative inline-flex rounded-full h-2 w-2 bg-slate-500"></span>
                    </span>
                    Daemon Inactive - Click Deploy to start
                </div>
                {% endif %}
                
                <div id="email-toast" class="hidden mt-2 p-3 w-full rounded-xl bg-indigo-500/10 border border-indigo-500/20 text-indigo-300 text-xs text-center font-medium shadow-lg transition-all duration-500">
                    <span id="email-toast-msg"></span>
                </div>
            </div>
    </div>

    <script>
        const toggle = document.getElementById('toggle');
        const dirText = document.getElementById('dir-text');
        
        toggle.addEventListener('change', function() {
            if (this.checked) {
                dirText.innerHTML = '<span class="text-sky-300">DAPOLI ➔ MUMBAI</span>';
            } else {
                dirText.innerHTML = '<span class="text-blue-300">MUMBAI ➔ DAPOLI</span>';
            }
        });
        
        // Poll for email dispatch status
        setInterval(function() {
            fetch('/status')
            .then(res => res.json())
            .then(data => {
                if(data.last_email_status === 'success' && data.last_email_time) {
                    const toast = document.getElementById('email-toast');
                    toast.classList.remove('hidden');
                    document.getElementById('email-toast-msg').innerHTML = 
                        '📧 <strong>Success:</strong> PDF Report emailed at ' + data.last_email_time;
                }
            })
            .catch(err => console.error(err));
        }, 5000);
    </script>
</body>
</html>
"""

def load_config():
    if not os.path.exists("config.json"):
        return {"target_date": "", "receiver_email": "", "swap_locations": False}
    with open("config.json", "r") as f:
        return json.load(f)

def save_config(data):
    with open("config.json", "w") as f:
        json.dump(data, f, indent=4)

@app.route("/")
def index():
    global bot_thread
    status = request.args.get('status')
    
    msg = None
    if status == 'updated':
        msg = "Our bot is now actively searching! We will send you the results directly to your specified email ID."
    elif status == 'stopped':
        msg = None
        
    # Check if thread is active
    is_running = bot_thread is not None and bot_thread.is_alive()
    
    return render_template_string(HTML_TEMPLATE, config=load_config(), status_msg=msg, is_running=is_running)

@app.route("/status")
def bot_status():
    global bot_thread
    return jsonify({
        "is_running": bot_thread is not None and bot_thread.is_alive(),
        "last_email_time": getattr(msrtc_bot, 'last_email_time', None),
        "last_email_status": getattr(msrtc_bot, 'last_email_status', None)
    })

@app.route("/update", methods=["POST"])
def update_config():
    global bot_thread
    
    data = load_config()
    data["target_date"] = request.form.get("target_date")
    data["receiver_email"] = request.form.get("receiver_email")
    data["swap_locations"] = 'swap_locations' in request.form
    
    save_config(data)
    
    # Start the bot only when deploy is clicked and it's not already running
    if bot_thread is None or not bot_thread.is_alive():
        bot_thread = threading.Thread(target=msrtc_bot.run_continuously, daemon=True)
        bot_thread.start()
        
    return redirect(url_for('index', status='updated'))

@app.route("/stop", methods=["POST"])
def stop_bot():
    global bot_thread
    msrtc_bot.bot_active = False
    
    # Wait up to 2 seconds for the thread to actually finish shutting down
    # so that the UI doesn't reload while it's still technically alive
    if bot_thread is not None and bot_thread.is_alive():
        bot_thread.join(timeout=2.0)
        
    return redirect(url_for('index', status='stopped'))

if __name__ == "__main__":
    # The bot thread will NO LONGER start automatically here.
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
