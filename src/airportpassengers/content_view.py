from views import *

content = VStack(
    Image.system("globe")
        .font(Font.TITLE)
        .foreground(Color.ACCENT),
    Text("Hello, world!"),
).padding()
