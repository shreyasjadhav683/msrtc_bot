from flask import Flask, render_template_string, request, jsonify, redirect, url_for
import json
import threading
import msrtc_bot
import os

app = Flask(__name__)

# Basic HTML template using Tailwind CSS for premium aesthetic
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MSRTC Bot Dashboard</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap" rel="stylesheet">
    <style>
        body {
            font-family: 'Inter', sans-serif;
            background: linear-gradient(135deg, #0f172a 0%, #1e1b4b 100%);
            color: #f8fafc;
            min-height: 100vh;
        }
        .glass-panel {
            background: rgba(255, 255, 255, 0.05);
            backdrop-filter: blur(12px);
            -webkit-backdrop-filter: blur(12px);
            border: 1px solid rgba(255, 255, 255, 0.1);
            box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.5);
        }
        .input-glass {
            background: rgba(0, 0, 0, 0.2);
            border: 1px solid rgba(255, 255, 255, 0.1);
            color: white;
            transition: all 0.3s ease;
        }
        .input-glass:focus {
            outline: none;
            border-color: #8b5cf6;
            box-shadow: 0 0 0 2px rgba(139, 92, 246, 0.3);
            background: rgba(0, 0, 0, 0.4);
        }
        /* Custom Toggle Switch */
        .toggle-checkbox:checked {
            right: 0;
            border-color: #8b5cf6;
        }
        .toggle-checkbox:checked + .toggle-label {
            background-color: #8b5cf6;
        }
        .btn-gradient {
            background: linear-gradient(to right, #8b5cf6, #3b82f6);
            transition: transform 0.2s, box-shadow 0.2s;
        }
        .btn-gradient:hover {
            transform: translateY(-2px);
            box-shadow: 0 10px 25px -5px rgba(139, 92, 246, 0.5);
        }
    </style>
</head>
<body class="flex items-center justify-center p-4">

    <div class="glass-panel w-full max-w-lg rounded-3xl p-8 relative overflow-hidden">
        
        <!-- Decoration -->
        <div class="absolute -top-24 -right-24 w-48 h-48 bg-purple-500 rounded-full mix-blend-multiply filter blur-3xl opacity-30 animate-blob"></div>
        <div class="absolute -bottom-24 -left-24 w-48 h-48 bg-blue-500 rounded-full mix-blend-multiply filter blur-3xl opacity-30 animate-blob animation-delay-2000"></div>

        <div class="relative z-10">
            <h1 class="text-3xl font-bold mb-2 bg-clip-text text-transparent bg-gradient-to-r from-purple-400 to-blue-400">MSRTC AutoBot</h1>
            <p class="text-slate-400 text-sm mb-8">Manage your continuous bus checker daemon</p>

            {% if status_msg %}
            <div class="mb-6 p-4 rounded-xl bg-green-500/20 border border-green-500/30 text-green-300 text-sm flex items-center shadow-lg">
                <svg class="w-5 h-5 mr-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"></path></svg>
                {{ status_msg }}
            </div>
            {% endif %}

            <form action="/update" method="POST" class="space-y-6">
                
                <div>
                    <label class="block text-sm font-medium text-slate-300 mb-2">Target Date (DD/MM/YYYY)</label>
                    <input type="text" name="target_date" value="{{ config.target_date }}" required
                        class="input-glass w-full rounded-xl px-4 py-3 text-sm" placeholder="e.g. 19/07/2026">
                </div>

                <div>
                    <label class="block text-sm font-medium text-slate-300 mb-2">Receiver Email</label>
                    <input type="email" name="receiver_email" value="{{ config.receiver_email }}" required
                        class="input-glass w-full rounded-xl px-4 py-3 text-sm" placeholder="you@email.com">
                </div>

                <div class="flex items-center justify-between p-4 rounded-xl bg-white/5 border border-white/5">
                    <div>
                        <h3 class="text-sm font-medium text-slate-200">Swap Route Direction</h3>
                        <p class="text-xs text-slate-400 mt-1">
                            {% if config.swap_locations %}
                                <span class="text-purple-400 font-semibold">DAPOLI ➔ MUMBAI</span>
                            {% else %}
                                <span class="text-blue-400 font-semibold">MUMBAI ➔ DAPOLI</span>
                            {% endif %}
                        </p>
                    </div>
                    
                    <div class="relative inline-block w-12 mr-2 align-middle select-none transition duration-200 ease-in">
                        <input type="checkbox" name="swap_locations" id="toggle" class="toggle-checkbox absolute block w-6 h-6 rounded-full bg-white border-4 border-slate-700 appearance-none cursor-pointer z-10 transition-transform duration-300 ease-in-out" {% if config.swap_locations %}checked{% endif %}/>
                        <label for="toggle" class="toggle-label block overflow-hidden h-6 rounded-full bg-slate-700 cursor-pointer"></label>
                    </div>
                </div>

                <button type="submit" class="btn-gradient w-full py-4 rounded-xl font-semibold text-white tracking-wide mt-4 shadow-lg flex justify-center items-center">
                    <svg class="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 7H5a2 2 0 00-2 2v9a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-3m-1 4l-3 3m0 0l-3-3m3 3V4"></path></svg>
                    Save & Update Bot
                </button>
            </form>
            
            <div class="mt-8 pt-6 border-t border-white/10 text-center">
                <div class="inline-flex items-center px-3 py-1 rounded-full bg-green-500/10 border border-green-500/20 text-green-400 text-xs font-medium">
                    <span class="w-2 h-2 rounded-full bg-green-500 mr-2 animate-pulse"></span>
                    Bot daemon is running
                </div>
            </div>
            
        </div>
    </div>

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
    status = request.args.get('status')
    msg = "Bot configuration updated successfully. Changes apply on the next loop." if status == 'updated' else None
    return render_template_string(HTML_TEMPLATE, config=load_config(), status_msg=msg)

@app.route("/update", methods=["POST"])
def update_config():
    data = load_config()
    data["target_date"] = request.form.get("target_date")
    data["receiver_email"] = request.form.get("receiver_email")
    data["swap_locations"] = 'swap_locations' in request.form
    
    save_config(data)
    return redirect(url_for('index', status='updated'))

if __name__ == "__main__":
    # In local development, we spawn the bot thread here.
    # When running with gunicorn in production, we could spawn it here or in a separate worker.
    bot_thread = threading.Thread(target=msrtc_bot.run_continuously, daemon=True)
    bot_thread.start()
    
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
