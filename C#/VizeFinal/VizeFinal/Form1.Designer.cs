namespace VizeFinal
{
    partial class NotBilgisi
    {
        /// <summary>
        ///  Required designer variable.
        /// </summary>
        private System.ComponentModel.IContainer components = null;

        /// <summary>
        ///  Clean up any resources being used.
        /// </summary>
        /// <param name="disposing">true if managed resources should be disposed; otherwise, false.</param>
        protected override void Dispose(bool disposing)
        {
            if (disposing && (components != null))
            {
                components.Dispose();
            }
            base.Dispose(disposing);
        }

        #region Windows Form Designer generated code

        /// <summary>
        ///  Required method for Designer support - do not modify
        ///  the contents of this method with the code editor.
        /// </summary>
        private void InitializeComponent()
        {
            btn1 = new Button();
            label1 = new Label();
            label2 = new Label();
            lbl2 = new Label();
            lbl1 = new Label();
            tb1 = new TextBox();
            tb2 = new TextBox();
            SuspendLayout();
            // 
            // btn1
            // 
            btn1.Location = new Point(398, 515);
            btn1.Name = "btn1";
            btn1.Size = new Size(150, 34);
            btn1.TabIndex = 0;
            btn1.Text = "Hesapla";
            btn1.UseVisualStyleBackColor = true;
            btn1.Click += btn1_Click;
            // 
            // label1
            // 
            label1.AutoSize = true;
            label1.Location = new Point(293, 324);
            label1.Name = "label1";
            label1.Size = new Size(42, 25);
            label1.TabIndex = 1;
            label1.Text = "vize";
            // 
            // label2
            // 
            label2.AutoSize = true;
            label2.Location = new Point(293, 426);
            label2.Name = "label2";
            label2.Size = new Size(45, 25);
            label2.TabIndex = 2;
            label2.Text = "final";
            // 
            // lbl2
            // 
            lbl2.AutoSize = true;
            lbl2.Location = new Point(702, 515);
            lbl2.Name = "lbl2";
            lbl2.Size = new Size(220, 25);
            lbl2.TabIndex = 3;
            lbl2.Text = "Kalıp kalmamama durumu";
            // 
            // lbl1
            // 
            lbl1.AutoSize = true;
            lbl1.Location = new Point(702, 426);
            lbl1.Name = "lbl1";
            lbl1.Size = new Size(123, 25);
            lbl1.TabIndex = 4;
            lbl1.Text = "NOt ortalamsı";
            // 
            // tb1
            // 
            tb1.Location = new Point(398, 318);
            tb1.Name = "tb1";
            tb1.Size = new Size(150, 31);
            tb1.TabIndex = 5;
            // 
            // tb2
            // 
            tb2.Location = new Point(398, 420);
            tb2.Name = "tb2";
            tb2.Size = new Size(150, 31);
            tb2.TabIndex = 0;
            tb2.TextChanged += textBox2_TextChanged;
            // 
            // NotBilgisi
            // 
            AutoScaleDimensions = new SizeF(10F, 25F);
            AutoScaleMode = AutoScaleMode.Font;
            BackColor = SystemColors.ActiveBorder;
            ClientSize = new Size(1195, 918);
            Controls.Add(tb2);
            Controls.Add(tb1);
            Controls.Add(lbl1);
            Controls.Add(lbl2);
            Controls.Add(label2);
            Controls.Add(label1);
            Controls.Add(btn1);
            Name = "NotBilgisi";
            Text = "Notbilgisi";
            ResumeLayout(false);
            PerformLayout();
        }

        #endregion

        private Button btn1;
        private Label label1;
        private Label label2;
        private Label lbl2;
        private Label lbl1;
        private TextBox tb1;
        private TextBox tb2;
    }
}
